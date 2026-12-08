// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.nio.charset.StandardCharsets;

/**
 * Loading libraries for {@code _ctypes} (N6 ticket 6, plan 1.5 "Loading", 1.9 B6, 1.10 C2): the names of
 * {@code _pyjvm_rawffi} that open a library and find an address in it. A library is a Python int (the handle:
 * {@code dlopen} or {@code LoadLibraryExW}'s result); nothing is unloaded implicitly.
 * <ul>
 * <li>Linux: {@code dlopen(name | None, mode=0)} (the mode is honoured, {@code RTLD_NOW} is always added as CPython does),
 * {@code dlclose(handle)}, {@code dlsym(handle, name)} (OSError with the system's text), {@code dllist()} (through
 * {@code dl_iterate_phdr}), {@code RTLD_*};</li>
 * <li>Windows: {@code LoadLibrary(name, load_flags=0)}, {@code FreeLibrary(handle)}, {@code FormatError(code=0)},
 * {@code check_HRESULT(hresult)}; {@code RTLD_LOCAL} and {@code RTLD_GLOBAL} are 0; a symbol name may be an ordinal,
 * masked to 16 bits as CPython does;</li>
 * <li>both: the class {@code CDLL(name, mode=-1, handle=0)} with {@code getaddressindll(name)}, {@code get_libc()}, and in the submodule
 * {@code alt}: {@code CDLL} / {@code WinDLL} (Windows) with {@code fromhandle(handle)} (a borrowed library: nothing here
 * ever closes a handle it did not open), {@code getaddressindll} (a missing symbol is {@code ValueError}),
 * {@code getidentifier()}, {@code __int__}, and {@code get_libc()}. {@code getfunc} is added to the {@code alt} classes
 * by ticket 7 ({@link #altCdll}, {@link #altWindll}).</li>
 * </ul>
 * The two OS classes are named only behind {@code ImportSupport.WINDOWS}, so Windows never loads a {@code Posix*} class
 * and Linux never a {@code Windows*} class. Java never reads or writes errno or the last error for ctypes' flags.
 */
final class CtypesDl {
    private CtypesDl() {}

    private static final String MODULE = "_pyjvm_rawffi";
    private static final Object REQUIRED = CtypesRawModule.REQUIRED;

    /** The library classes, for ticket 7 (it adds {@code getfunc} to the two {@code alt} classes); null before {@link #install}. */
    static PyClass rawCdll, altCdll, altWindll;

    /** The state of a library object: its handle, the name shown in messages, and whether it is an {@code alt} class. */
    record Lib(long handle, String name, boolean alt) {}

    /** {@code _pyjvm_rawffi.alt}: the module object, created by whichever ticket's {@code install} runs first. */
    static synchronized PyModule altModule(PyModule m) {
        if (m.attrs.get("alt") instanceof PyModule alt) return alt;
        PyModule alt = new PyModule(MODULE + ".alt", CtypesDl.class.getName());
        m.attrs.put("alt", alt);
        return alt;
    }

    static synchronized void install(PyModule m) {
        if (rawCdll == null) {
            rawCdll = libClass("CDLL", false, false);
            altCdll = libClass("CDLL", true, false);
            if (ImportSupport.WINDOWS) altWindll = libClass("WinDLL", true, true);
        }
        m.attrs.put("CDLL", rawCdll);
        NativeTypes.fn(m, "get_libc", (a, k) -> { CtypesRawModule.args("get_libc", a, k, new String[0], new Object[0]); return libc(rawCdll); });
        PyModule alt = altModule(m);
        alt.attrs.put("CDLL", altCdll);
        if (altWindll != null) alt.attrs.put("WinDLL", altWindll);
        NativeTypes.fn(alt, "get_libc", (a, k) -> { CtypesRawModule.args("get_libc", a, k, new String[0], new Object[0]); return libc(altCdll); });
        if (ImportSupport.WINDOWS) installWindows(m);
        else installPosix(m);
    }

    /** {@code dlsym(handle, name)}: POSIX only, as in CPython's {@code _ctypes} (Windows looks symbols up through the library classes). */
    private static void installDlsym(PyModule m) {
        NativeTypes.fn(m, "dlsym", (a, k) -> {
            Object[] v = CtypesRawModule.args("dlsym", a, k, new String[]{"handle", "name"}, new Object[]{REQUIRED, REQUIRED});
            String[] err = new String[1];
            long at = lookup(CtypesCodes.truncate(v[0]), v[1], err);
            if (at != 0) return CtypesCodes.unsigned64(at);
            throw new PyException("OSError", err[0]);
        });
    }

    private static void installWindows(PyModule m) {
        m.attrs.put("RTLD_LOCAL", 0L);
        m.attrs.put("RTLD_GLOBAL", 0L);
        NativeTypes.fn(m, "LoadLibrary", (a, k) -> {
            Object[] v = CtypesRawModule.args("LoadLibrary", a, k, new String[]{"name", "load_flags"}, new Object[]{REQUIRED, 0L});
            if (!(v[0] instanceof String)) throw new PyException("TypeError", "LoadLibrary() argument 1 must be str, not " + PyRuntime.typeName(v[0]));
            return CtypesCodes.unsigned64(open(v[0], (int) CtypesCodes.truncate(v[1])));
        });
        NativeTypes.fn(m, "FreeLibrary", (a, k) -> {
            WindowsCtypesDl.freeLibrary(CtypesCodes.truncate(CtypesRawModule.args("FreeLibrary", a, k, new String[]{"handle"}, new Object[]{REQUIRED})[0]));
            return null;
        });
        NativeTypes.fn(m, "FormatError", (a, k) -> {
            int code = (int) CtypesCodes.truncate(CtypesRawModule.args("FormatError", a, k, new String[]{"code"}, new Object[]{0L})[0]);
            // CPython: code 0 means the thread's last error; here the helper's per-thread copy (plan 1.10 C2)
            return WindowsCtypesDl.formatError(code != 0 ? code : CtypesNative.lastErrorGet());
        });
        NativeTypes.fn(m, "check_HRESULT", (a, k) -> {
            int hr = (int) CtypesCodes.truncate(CtypesRawModule.args("check_HRESULT", a, k, new String[]{"hresult"}, new Object[]{REQUIRED})[0]);
            if (hr >= 0) return (long) hr;
            throw WindowsNative.winError(hr, null);
        });
    }

    private static void installPosix(PyModule m) {
        installDlsym(m);
        m.attrs.put("RTLD_LAZY", (long) PosixCtypesDl.RTLD_LAZY);
        m.attrs.put("RTLD_NOW", (long) PosixCtypesDl.RTLD_NOW);
        m.attrs.put("RTLD_GLOBAL", (long) PosixCtypesDl.RTLD_GLOBAL);
        m.attrs.put("RTLD_LOCAL", (long) PosixCtypesDl.RTLD_LOCAL);
        m.attrs.put("RTLD_NODELETE", (long) PosixCtypesDl.RTLD_NODELETE);
        m.attrs.put("RTLD_NOLOAD", (long) PosixCtypesDl.RTLD_NOLOAD);
        m.attrs.put("RTLD_DEEPBIND", (long) PosixCtypesDl.RTLD_DEEPBIND);
        NativeTypes.fn(m, "dlopen", (a, k) -> {
            Object[] v = CtypesRawModule.args("dlopen", a, k, new String[]{"name", "mode"}, new Object[]{REQUIRED, 0L});
            return CtypesCodes.unsigned64(open(v[0], (int) CtypesCodes.truncate(v[1])));
        });
        NativeTypes.fn(m, "dlclose", (a, k) -> {
            PosixCtypesDl.dlclose(CtypesCodes.truncate(CtypesRawModule.args("dlclose", a, k, new String[]{"handle"}, new Object[]{REQUIRED})[0]));
            return null;
        });
        NativeTypes.fn(m, "dllist", (a, k) -> { CtypesRawModule.args("dllist", a, k, new String[0], new Object[0]); return PosixCtypesDl.dllist(); });
    }

    // ---- the dispatch to the OS classes ---------------------------------------------------------------------------

    /** {@code dlopen} / {@code LoadLibraryExW}: the handle. {@code name} is a str, bytes or path-like (None on Linux: the main program). */
    static long open(Object name, int mode) {
        if (ImportSupport.WINDOWS) return WindowsCtypesDl.loadLibrary(windowsName(name), mode);
        return PosixCtypesDl.dlopen(PosixCtypesDl.nameBytes(name), mode);
    }

    private static String windowsName(Object name) {
        if (name instanceof String s) return s;
        if (name instanceof PyBytes b) return new String(b.data, StandardCharsets.UTF_8);
        throw new PyException("TypeError", "LoadLibrary() argument 1 must be str, not " + PyRuntime.typeName(name));
    }

    /**
     * The address of {@code name} in the library {@code handle}, or 0 with the system's text in {@code err[0]} (dlerror
     * on Linux, the Win32 error code as text on Windows). {@code name} is a str; on Windows an int is an ordinal.
     */
    static long lookup(long handle, Object name, String[] err) {
        if (name instanceof String s && s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
        if (ImportSupport.WINDOWS) {
            if (name instanceof String) return WindowsCtypesDl.getProcAddress(handle, name, err);
            if (name instanceof Long || name instanceof BigInteger) {
                // CPython: PyLong_AsUnsignedLongMask(obj) & 0xFFFF
                long o = BuiltinsExtra.rangeIndex(name).longValue() & 0xFFFFL;
                return WindowsCtypesDl.getProcAddress(handle, (Object) o, err);
            }
            throw new PyException("TypeError", "function name must be string or integer");
        }
        if (!(name instanceof String s)) throw new PyException("TypeError", "function name must be str, not " + PyRuntime.typeName(name));
        return PosixCtypesDl.dlsym(handle, Codecs.encode(s, "utf-8", "surrogateescape"), err);
    }

    // ---- the library classes --------------------------------------------------------------------------------------

    private static PyClass libClass(String name, boolean alt, boolean winDll) {
        Class<?> c = CtypesDl.class;
        PyClass k = NativeTypes.define(alt ? MODULE + ".alt" : MODULE, name, null);
        PyRuntime.classAddMethodEx(k, "__new__", c, alt ? (winDll ? "newAltWin" : "newAlt") : "newRaw", "static", "", "cls,name,mode,handle", "", null, null,
            NativeTypes.defaults("mode", -1L, "handle", 0L), "<native>", 0L);
        PyRuntime.classAddAttr(k, "__new__", k.methods.get("__new__").function);
        NativeTypes.method(k, c, "getaddressindll", alt ? "addressAlt" : "addressRaw", "self,name");
        if (alt) {
            PyRuntime.classAddMethodEx(k, "fromhandle", c, "fromHandle", "class", "", "cls,handle", "", null, null, new PyDict(), "<native>", 0L);
            PyRuntime.classAddAttr(k, "fromhandle", PyRuntime.methodDescriptor(k.methods.get("fromhandle").function, "class"));
            NativeTypes.method(k, c, "getidentifier", "identifier", "self");
            NativeTypes.method(k, c, "__int__", "identifier", "self");
        }
        NativeTypes.noPickle(k, false);
        NativeTypes.finish(k);
        NativeTypes.seal(k);
        return k;
    }

    /** {@code CDLL(name, mode=-1, handle=0)}: opens {@code name} (a negative mode is 0), or wraps the given handle. */
    private static Object make(Object cls, Object name, Object mode, Object handle) {
        PyClass k = (PyClass) cls;
        long h = CtypesCodes.truncate(handle);
        String shown = name == null ? "<None>" : name instanceof PyBytes b ? new String(b.data, StandardCharsets.UTF_8) : String.valueOf(name);
        if (h == 0) {
            long m = CtypesCodes.truncate(mode);
            h = open(name, m < 0 ? 0 : (int) m);
        }
        return NativeTypes.newInstance(k, new Lib(h, shown, k != rawCdll));
    }

    public static Object newRaw(Object cls, Object name, Object mode, Object handle) { return make(cls, name, mode, handle); }

    public static Object newAlt(Object cls, Object name, Object mode, Object handle) { return make(cls, name, mode, handle); }

    public static Object newAltWin(Object cls, Object name, Object mode, Object handle) { return make(cls, name, mode, handle); }

    /** {@code alt.CDLL.fromhandle(handle)}: a borrowed library over an int handle. */
    public static Object fromHandle(Object cls, Object handle) {
        long h = CtypesCodes.truncate(handle);
        return NativeTypes.newInstance((PyClass) cls, new Lib(h, "<handle 0x" + Long.toHexString(h) + ">", true));
    }

    private static Lib lib(Object self) { return NativeTypes.state(self, Lib.class, MODULE + ".CDLL"); }

    private static long find(Lib l, Object name) {
        String[] err = new String[1];
        long at = lookup(l.handle(), name, err);
        if (at != 0) return at;
        String shown = String.valueOf(name);
        throw new PyException("ValueError", l.alt() ? "No symbol " + shown + " found in library " + l.name() : "Cannot find symbol " + shown);
    }

    public static Object addressAlt(Object self, Object name) { return CtypesCodes.unsigned64(find(lib(self), name)); }

    public static Object addressRaw(Object self, Object name) { return CtypesCodes.unsigned64(find(lib(self), name)); }

    public static Object identifier(Object self) { return CtypesCodes.unsigned64(lib(self).handle()); }

    /** The C library as a library object of class {@code cls}: {@code libc.so.6} on Linux, {@code ucrtbase.dll} on Windows. */
    private static Object libc(PyClass cls) {
        String name = ImportSupport.WINDOWS ? "ucrtbase.dll" : "libc.so.6";
        return NativeTypes.newInstance(cls, new Lib(open(name, 0), name, cls != rawCdll));
    }
}
