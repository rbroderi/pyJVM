// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;

import java.lang.foreign.MemorySegment;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The builtin module {@code _pyjvm_rawffi} (N6 plan 1.5): the primitive layer under the vendored {@code _ctypes}
 * package, with the names and semantics of PyPy's {@code _rawffi} ({@code pypy/module/_rawffi/interp_rawffi.py}) that
 * the package uses, plus the pyJVM extensions of plan 1.5 and 1.9. This class holds the module functions of ticket 4:
 * <ul>
 * <li>{@code sizeof(letter)}, {@code alignment(letter)}; {@code Array} ({@link CtypesRawArray});</li>
 * <li>{@code charp2string}, {@code charp2rawstring}, {@code wcharp2unicode}, {@code wcharp2rawunicode} (reads at an
 * address), {@code rawstring2charp(address, source, offset=0, size=-1)} (a copy from any bytes-like source);</li>
 * <li>{@code newmemoryview(view, itemsize, format, shape=None)} (the byte view itself until ticket 16),
 * {@code raw_address(view)}, {@code share_address(view)}, {@code write_unraisable(err_msg, exc, obj)};</li>
 * <li>{@code handle_of(obj)} / {@code object_of(id)}: the {@code py_object} table (ids, never addresses);</li>
 * <li>{@code get_errno}, {@code set_errno}, {@code get_last_error}, {@code set_last_error}: the helper's per-thread
 * copies (plan 1.9 B8);</li>
 * <li>{@code FUNCFLAG_*}, {@code SIZEOF_TIME_T}, {@code CTYPES_MAX_ARGCOUNT}, {@code memmove_addr},
 * {@code memset_addr}; the test hook {@code _live_blocks()}.</li>
 * </ul>
 * {@link #create} loads the helper first ({@link CtypesNative#load}: an ImportError when it is missing) and then
 * installs the names of the later tickets' classes ({@code CtypesRawStruct}, {@code CtypesDl}, {@code CtypesCall},
 * {@code CtypesCallback}).
 */
final class CtypesRawModule {
    private CtypesRawModule() {}

    static final Object REQUIRED = new Object();

    static PyModule create() {
        CtypesNative.load();
        PyModule m = new PyModule("_pyjvm_rawffi", CtypesRawModule.class.getName());
        NativeTypes.fn(m, "sizeof", (a, k) -> codeInfo("sizeof", a, k, true));
        NativeTypes.fn(m, "alignment", (a, k) -> codeInfo("alignment", a, k, false));
        CtypesRawArray.install(m);
        NativeTypes.fn(m, "charp2string", (a, k) -> charp2string(a, k));
        NativeTypes.fn(m, "charp2rawstring", (a, k) -> charp2rawstring(a, k));
        NativeTypes.fn(m, "wcharp2unicode", (a, k) -> wcharp2unicode(a, k));
        NativeTypes.fn(m, "wcharp2rawunicode", (a, k) -> wcharp2rawunicode(a, k));
        NativeTypes.fn(m, "rawstring2charp", (a, k) -> rawstring2charp(a, k));
        NativeTypes.fn(m, "newmemoryview", (a, k) -> newmemoryview(a, k));
        NativeTypes.fn(m, "raw_address", (a, k) -> rawAddress(args("raw_address", a, k, new String[]{"view"}, new Object[]{REQUIRED})[0]));
        NativeTypes.fn(m, "share_address", (a, k) -> shareAddress(args("share_address", a, k, new String[]{"view"}, new Object[]{REQUIRED})[0]));   // Q1b T8
        NativeTypes.fn(m, "write_unraisable", (a, k) -> writeUnraisable(a, k));
        NativeTypes.fn(m, "handle_of", (a, k) -> PyObjects.handleOf(args("handle_of", a, k, new String[]{"obj"}, new Object[]{REQUIRED})[0]));
        NativeTypes.fn(m, "object_of", (a, k) -> PyObjects.objectOf(CtypesCodes.truncate(args("object_of", a, k, new String[]{"id"}, new Object[]{REQUIRED})[0])));
        NativeTypes.fn(m, "get_errno", (a, k) -> { args("get_errno", a, k, new String[0], new Object[0]); return (long) CtypesNative.errnoGet(); });
        NativeTypes.fn(m, "set_errno", (a, k) -> {
            CtypesNative.errnoSet((int) CtypesCodes.truncate(args("set_errno", a, k, new String[]{"errno"}, new Object[]{REQUIRED})[0]));
            return null;
        });
        NativeTypes.fn(m, "get_last_error", (a, k) -> {
            args("get_last_error", a, k, new String[0], new Object[0]);
            return CtypesNative.lastErrorGet() & 0xFFFFFFFFL;
        });
        NativeTypes.fn(m, "set_last_error", (a, k) -> {
            CtypesNative.lastErrorSet((int) CtypesCodes.truncate(args("set_last_error", a, k, new String[]{"error"}, new Object[]{REQUIRED})[0]));
            return null;
        });
        NativeTypes.fn(m, "_live_blocks", (a, k) -> { args("_live_blocks", a, k, new String[0], new Object[0]); return CtypesMem.liveBlocks(); });
        if (ImportSupport.WINDOWS) m.attrs.put("FUNCFLAG_STDCALL", 0L);
        m.attrs.put("FUNCFLAG_CDECL", 1L);
        m.attrs.put("FUNCFLAG_HRESULT", 2L);
        m.attrs.put("FUNCFLAG_PYTHONAPI", 4L);
        m.attrs.put("FUNCFLAG_USE_ERRNO", 8L);
        m.attrs.put("FUNCFLAG_USE_LASTERROR", 16L);
        m.attrs.put("SIZEOF_TIME_T", 8L);
        m.attrs.put("CTYPES_MAX_ARGCOUNT", 1024L);
        m.attrs.put("memmove_addr", CtypesCodes.unsigned64(CtypesNative.memmoveAddr()));
        m.attrs.put("memset_addr", CtypesCodes.unsigned64(CtypesNative.memsetAddr()));
        CtypesRawStruct.install(m);
        CtypesDl.install(m);
        AuditEvents.ctypes(m);   // pyJVM: ticket 16, ctypes.dlopen
        CtypesCall.install(m);
        CtypesCallback.install(m);
        return m;
    }

    /** Positional-or-keyword arguments by name; {@link #REQUIRED} marks a parameter without default. */
    static Object[] args(String fname, List<Object> a, Map<Object, Object> k, String[] names, Object[] defaults) {
        if (a.size() > names.length) {
            throw new PyException("TypeError", fname + "() takes at most " + names.length + " argument" + (names.length == 1 ? "" : "s") + " (" + a.size() + " given)");
        }
        Object[] out = new Object[names.length];
        for (int i = 0; i < names.length; i++) out[i] = i < a.size() ? a.get(i) : defaults[i];
        if (k != null) {
            for (Map.Entry<Object, Object> e : k.entrySet()) {
                int at = -1;
                for (int i = 0; i < names.length; i++) if (names[i].equals(e.getKey())) at = i;
                if (at < 0) throw new PyException("TypeError", fname + "() got an unexpected keyword argument '" + e.getKey() + "'");
                if (at < a.size()) throw new PyException("TypeError", fname + "() got multiple values for argument '" + names[at] + "'");
                out[at] = e.getValue();
            }
        }
        for (int i = 0; i < names.length; i++) {
            if (out[i] == REQUIRED) throw new PyException("TypeError", fname + "() missing required argument '" + names[i] + "' (pos " + (i + 1) + ")");
        }
        return out;
    }

    // ---- sizes ------------------------------------------------------------------------------------------------------

    /** {@code sizeof(letter)} / {@code alignment(letter)}: letters only, PyPy's texts. */
    private static Object codeInfo(String fname, List<Object> a, Map<Object, Object> k, boolean size) {
        Object letter = args(fname, a, k, new String[]{"tp_letter"}, new Object[]{REQUIRED})[0];
        if (!(letter instanceof String s)) throw new PyException("TypeError", fname + "() argument must be str, not " + PyRuntime.typeName(letter));
        if (s.length() != 1) throw new PyException("ValueError", "Expecting string of length one");
        CtypesCodes.Code code = CtypesCodes.find(s);
        if (code == null) throw new PyException("ValueError", "Unknown type specification " + s);
        return (long) (size ? code.size() : code.alignment());
    }

    // ---- strings at an address --------------------------------------------------------------------------------------

    private static Object[] addressArgs(String fname, List<Object> a, Map<Object, Object> k) {
        Object[] v = args(fname, a, k, new String[]{"address", "maxlength"}, new Object[]{REQUIRED, -1L});
        return new Object[]{CtypesCodes.truncate(v[0]), CtypesRawArray.index(v[1])};
    }

    private static PyException nullAccess() { return new PyException("ValueError", "NULL pointer access"); }

    /** {@code charp2string(address, maxlength=-1)}: None for 0; the bytes up to the first NUL, at most maxlength. */
    static Object charp2string(List<Object> a, Map<Object, Object> k) {
        Object[] v = addressArgs("charp2string", a, k);
        return charp2string((long) v[0], (long) v[1]);
    }

    private static Object charp2string(long address, long maxlength) {
        if (address == 0) return null;
        long n = 0;
        while ((maxlength < 0 || n < maxlength) && CtypesMem.ALL.get(JAVA_BYTE, address + n) != 0) n++;
        return new PyBytes(bytesAt(address, n));
    }

    /** {@code charp2rawstring(address, maxlength=-1)}: exactly maxlength bytes; -1 is {@code charp2string}. */
    static Object charp2rawstring(List<Object> a, Map<Object, Object> k) {
        Object[] v = addressArgs("charp2rawstring", a, k);
        long address = (long) v[0], maxlength = (long) v[1];
        if (maxlength == -1) return charp2string(address, -1);
        if (maxlength < 0) maxlength = 0;
        if (address == 0 && maxlength > 0) throw nullAccess();
        return new PyBytes(bytesAt(address, maxlength));
    }

    private static byte[] bytesAt(long address, long n) {
        if (n > Integer.MAX_VALUE - 8) throw new PyException("OverflowError", "string is too large");
        byte[] out = new byte[(int) n];
        if (n > 0) MemorySegment.copy(CtypesMem.ALL, JAVA_BYTE, address, out, 0, (int) n);
        return out;
    }

    /** {@code wcharp2unicode(address, maxlength=-1)}: None for 0; the wchar_t units up to NUL, at most maxlength. */
    static Object wcharp2unicode(List<Object> a, Map<Object, Object> k) {
        Object[] v = addressArgs("wcharp2unicode", a, k);
        return wcharp2unicode((long) v[0], (long) v[1]);
    }

    private static Object wcharp2unicode(long address, long maxlength) {
        if (address == 0) return null;
        int w = CtypesCodes.wcharSize();
        long n = 0;
        while ((maxlength < 0 || n < maxlength) && CtypesCodes.loadWchar(address + n * w) != 0) n++;
        return wcharString(address, n);
    }

    /** {@code wcharp2rawunicode(address, maxlength=-1)}: exactly maxlength units; -1 is {@code wcharp2unicode}. */
    static Object wcharp2rawunicode(List<Object> a, Map<Object, Object> k) {
        Object[] v = addressArgs("wcharp2rawunicode", a, k);
        long address = (long) v[0], maxlength = (long) v[1];
        if (maxlength == -1) return wcharp2unicode(address, -1);
        if (maxlength < 0) maxlength = 0;
        if (address == 0 && maxlength > 0) throw nullAccess();
        return wcharString(address, maxlength);
    }

    /** {@code n} wchar_t units at {@code address} as a str: UTF-16 on Windows, code points on Linux. */
    private static String wcharString(long address, long n) {
        if (n > Integer.MAX_VALUE / 2) throw new PyException("OverflowError", "string is too large");
        int w = CtypesCodes.wcharSize();
        StringBuilder sb = new StringBuilder((int) n);
        for (long i = 0; i < n; i++) {
            long unit = CtypesCodes.loadWchar(address + i * w);
            if (w == 2) sb.append((char) unit);
            else sb.append(CtypesCodes.wcharString(unit));
        }
        return sb.toString();
    }

    /**
     * {@code rawstring2charp(address, newcontent, offset=0, size=-1)}: copies {@code newcontent[offset:offset+size]}
     * (any bytes-like object; size -1 is to the end) to {@code address}.
     */
    static Object rawstring2charp(List<Object> a, Map<Object, Object> k) {
        Object[] v = args("rawstring2charp", a, k, new String[]{"address", "newcontent", "offset", "size"}, new Object[]{REQUIRED, REQUIRED, 0L, -1L});
        long address = CtypesCodes.truncate(v[0]);
        byte[] src = IoUtil.bytesLike(v[1]);
        long offset = CtypesRawArray.index(v[2]);
        long size = CtypesRawArray.index(v[3]);
        if (size < 0) size = src.length - offset;
        if (offset < 0 || size < 0 || offset + size > src.length) throw new PyException("ValueError", "rawstring2charp: offset and size out of range of the source");
        if (size == 0) return null;
        if (address == 0) throw nullAccess();
        MemorySegment.copy(src, (int) offset, CtypesMem.ALL, JAVA_BYTE, address, (int) size);
        return null;
    }

    // ---- buffers ----------------------------------------------------------------------------------------------------

    /**
     * {@code newmemoryview(view, itemsize, format, shape=None)} (PyPy's signature): a view of the same bytes that reports
     * {@code format}, {@code itemsize} and {@code shape} (a list or tuple of dimensions; None: one dimension of
     * length/itemsize items). The shape must cover the view exactly. Item access is CPython's for such a format: refused
     * unless it is one native character (see PyMemoryView).
     */
    static Object newmemoryview(List<Object> a, Map<Object, Object> k) {
        Object[] v = args("newmemoryview", a, k, new String[]{"view", "itemsize", "format", "shape"}, new Object[]{REQUIRED, REQUIRED, REQUIRED, null});
        if (!(v[0] instanceof PyMemoryView view)) throw new PyException("TypeError", "newmemoryview() argument 1 must be memoryview, not " + PyRuntime.typeName(v[0]));
        view.checkReleased();
        long size = CtypesRawArray.index(v[1]);
        if (!(v[2] instanceof String format)) throw new PyException("TypeError", "newmemoryview() argument 3 must be str, not " + PyRuntime.typeName(v[2]));
        int[] dims = null;
        long total = size;
        if (v[3] != null) {
            Iterable<?> items = v[3] instanceof PyTuple t ? t.items : v[3] instanceof List<?> l ? l : null;
            if (items == null) throw new PyException("TypeError", "newmemoryview() argument 4 must be a list or tuple, not " + PyRuntime.typeName(v[3]));
            java.util.ArrayList<Integer> list = new java.util.ArrayList<>();
            for (Object d : items) {
                long n = CtypesRawArray.index(d);
                if (n < 0 || n > Integer.MAX_VALUE) throw new PyException("ValueError", "newmemoryview(): a dimension is out of range");
                list.add((int) n);
                total = Math.multiplyExact(total, n);
            }
            dims = new int[list.size()];
            for (int i = 0; i < dims.length; i++) dims[i] = list.get(i);
            if (dims.length != 0 && total != view.length) throw new PyException("ValueError", "newmemoryview(): the shape and itemsize do not cover the view");
        } else if (size <= 0 ? view.length != 0 : view.length % size != 0) {
            throw new PyException("ValueError", "newmemoryview(): the itemsize does not divide the size of the view");
        }
        if (size < 0 || size > Integer.MAX_VALUE) throw new PyException("ValueError", "newmemoryview(): itemsize is out of range");
        PyMemoryView out = new PyMemoryView(view.source, view.start, view.length, view.step).derivedFrom(view).inheritReadOnly(view);
        out.setLayout((int) size, format, dims);
        return out;
    }

    /** {@code raw_address(view)}: the address of the first byte of a unit-stride view over raw memory (plan 1.9 B1). */
    static Object rawAddress(Object o) {
        if (o instanceof PyMemoryView view && view.source instanceof CtypesMem mem && view.contiguous()) {
            view.checkReleased();
            return CtypesCodes.unsigned64(mem.address() + view.start);
        }
        throw new PyException("ValueError", "no raw address");
    }

    /**
     * Q1b T8: {@code share_address(view)}, what {@code from_buffer} shares: {@link #rawAddress}'s ctypes memory, and the
     * elements of an {@code array.array}. {@link ArrayData#address} moves the array's storage to its native block first
     * (once), so every later read and write of the array uses the memory handed out here. The block stays valid while
     * the view is not released: the view is an export (Q1 T4), and the array refuses to resize, so it never moves the
     * block, while an export lives. An array that never had storage (its {@code buffer_info()} address is 0) exports,
     * as CPython does, one static non-NULL zero-length buffer shared by all such arrays. {@code raw_address} does not
     * accept an array, so {@code from_buffer_copy} copies through the view and leaves a heap array on the heap.
     */
    static Object shareAddress(Object o) {
        if (o instanceof PyMemoryView view && view.source instanceof ArrayData arr && view.contiguous()) {
            view.checkReleased();
            long base = arr.address();
            return CtypesCodes.unsigned64(base == 0 ? EmptyExport.ADDRESS : base + view.start);
        }
        return rawAddress(o);
    }

    /** Q1b T8: CPython's static empty buffer of an array without storage (array_buffer_getbuf's {@code emptybuf}). */
    private static final class EmptyExport {
        static final long ADDRESS = java.lang.foreign.Arena.global().allocate(16, 16).address();
    }

    /** {@code write_unraisable(err_msg, exc, obj)}: {@code sys.unraisablehook} with that message and object (plan 1.9 B3). */
    static Object writeUnraisable(List<Object> a, Map<Object, Object> k) {
        Object[] v = args("write_unraisable", a, k, new String[]{"err_msg", "exc", "obj"}, new Object[]{REQUIRED, REQUIRED, REQUIRED});
        if (!(v[0] instanceof String msg)) throw new PyException("TypeError", "write_unraisable() argument 1 must be str, not " + PyRuntime.typeName(v[0]));
        PyException e;
        Object exc = v[1];
        if (exc instanceof PyException p) e = p;
        else if (exc instanceof PyExceptionValue || exc instanceof PyInstance i && i.cls.exceptionBase != null) e = ExceptionGroupSupport.throwableFor(exc);
        else throw new PyException("TypeError", "write_unraisable() argument 2 must be an exception, not " + PyRuntime.typeName(exc));
        WeakrefDelivery.unraisable(msg, v[2], e);
        return null;
    }

    // ---- the py_object table ----------------------------------------------------------------------------------------

    /**
     * {@code py_object} slots hold ids from this process-wide table (plan 1.5): {@code id -> weak reference}, and an
     * identity map back so one object keeps one id while it lives. The Python layer keeps the object alive (its
     * {@code _objects}); a dead or unknown id, and id 0, read as CPython's {@code ValueError: PyObject is NULL}.
     */
    static final class PyObjects {
        private PyObjects() {}

        /** None is Java null, which a weak reference cannot hold: it is stored as this key, which never dies. */
        private static final Object NONE = new Object();
        private static final ReferenceQueue<Object> QUEUE = new ReferenceQueue<>();
        private static final HashMap<Long, Entry> BY_ID = new HashMap<>();
        private static final HashMap<Integer, List<Entry>> BY_HASH = new HashMap<>();
        private static long next = 1;

        private static final class Entry extends WeakReference<Object> {
            final long id;
            final int hash;
            Entry(Object o, long id) {
                super(o, QUEUE);
                this.id = id;
                this.hash = System.identityHashCode(o);
            }
        }

        static synchronized Object handleOf(Object obj) {
            drain();
            Object key = obj == null ? NONE : obj;
            int hash = System.identityHashCode(key);
            List<Entry> bucket = BY_HASH.computeIfAbsent(hash, h -> new ArrayList<>(1));
            for (Entry e : bucket) if (e.get() == key) return e.id;
            Entry e = new Entry(key, next++);
            bucket.add(e);
            BY_ID.put(e.id, e);
            return e.id;
        }

        static synchronized Object objectOf(long id) {
            drain();
            Entry e = BY_ID.get(id);
            Object o = e == null ? null : e.get();
            if (o == null) throw new PyException("ValueError", "PyObject is NULL");
            return o == NONE ? null : o;
        }

        private static void drain() {
            for (Object r; (r = QUEUE.poll()) != null; ) {
                Entry e = (Entry) r;
                BY_ID.remove(e.id);
                List<Entry> bucket = BY_HASH.get(e.hash);
                if (bucket != null) {
                    bucket.remove(e);
                    if (bucket.isEmpty()) BY_HASH.remove(e.hash);
                }
            }
        }
    }
}
