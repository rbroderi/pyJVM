// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.lang.ref.Reference;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.concurrent.ConcurrentHashMap;

/**
 * {@code _pyjvm_rawffi.Array} and its instances (N6 plan 1.5; PyPy's {@code pypy/module/_rawffi/interp_array.py}).
 *
 * <p>{@code Array(shape)} is a shape: {@code shape} is a type letter (one cached shape per letter) or a
 * {@code (shape, n)} tuple, an array of {@code n} aggregates (one cached shape per {@code n}; {@code (array_shape, 1)}
 * is the array shape itself). A shape is called as {@code shape(length, items=None, autofree=False)} for a new owned,
 * zeroed block of {@code max(size * length, 8)} bytes, or {@code shape.fromaddress(address, length)} for a borrowed
 * view of someone else's memory; {@code shape.size_alignment(n=1)} is {@code (size * n, alignment)}.
 *
 * <p>Instances ({@code ArrayInstance}, and {@code ArrayInstanceAutoFree}, which has no {@code free}) give typed item
 * access by index ({@code 'c'} arrays also take simple slices), {@code len}, {@code buffer} (the address),
 * {@code shape}, {@code byptr()} (a length-1 {@code 'P'} array holding the address), {@code itemaddress(i)},
 * {@code resize(size)} (pyJVM extension, CPython's texts) and a builtin {@code __buffer__}, so
 * {@code memoryview(instance)} is a writable byte view of the block (plan 1.9 B2).
 */
final class CtypesRawArray {
    private CtypesRawArray() {}

    private static final String MODULE = "_pyjvm_rawffi";

    /** A shape with a size and an alignment: an Array shape here, a Structure shape in ticket 5. */
    interface Sized {
        long size();
        int alignment();
        /** The {@code (this, n)} array shapes made so far, by {@code n}. */
        ConcurrentHashMap<Long, PyInstance> arrayShapes();
    }

    /** The state of a raw instance with a memory block (array instances here; structure instances in ticket 5). */
    interface Raw {
        CtypesMem mem();
    }

    /** An Array shape: one letter code, or an aggregate repeated {@code count} times. */
    static final class Shape implements Sized {
        final CtypesCodes.Code code;   // null for an array of aggregates
        final char itemcode;           // PyPy's itemcode: the letter, or NUL for aggregates
        final long size;
        final int alignment;
        final ConcurrentHashMap<Long, PyInstance> arrayShapes = new ConcurrentHashMap<>();
        Shape(CtypesCodes.Code code, char itemcode, long size, int alignment) {
            this.code = code;
            this.itemcode = itemcode;
            this.size = size;
            this.alignment = alignment;
        }
        @Override public long size() { return size; }
        @Override public int alignment() { return alignment; }
        @Override public ConcurrentHashMap<Long, PyInstance> arrayShapes() { return arrayShapes; }
    }

    /** An array instance: its shape, length and block. */
    static final class Inst implements Raw {
        final Shape shape;
        final PyInstance shapeObj;
        final long length;
        final CtypesMem mem;
        Object keepAlive;   // byptr(): the instance whose address the pointer array holds
        Inst(Shape shape, PyInstance shapeObj, long length, CtypesMem mem) {
            this.shape = shape;
            this.shapeObj = shapeObj;
            this.length = length;
            this.mem = mem;
        }
        @Override public CtypesMem mem() { return mem; }
    }

    static PyClass arrayClass, instanceClass, autoFreeClass;
    private static final ConcurrentHashMap<Character, PyInstance> LETTERS = new ConcurrentHashMap<>();

    static synchronized void install(PyModule m) {
        if (arrayClass == null) {
            Class<?> c = CtypesRawArray.class;
            PyClass a = NativeTypes.define(MODULE, "Array", null);
            PyRuntime.classAddMethodEx(a, "__new__", c, "arrayNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
            PyRuntime.classAddAttr(a, "__new__", a.methods.get("__new__").function);
            NativeTypes.method(a, c, "__call__", "shapeCall", "self,length,items,autofree,minsize", NativeTypes.defaults("items", null, "autofree", 0L, "minsize", 0L));
            NativeTypes.method(a, c, "__repr__", "shapeRepr", "self");
            NativeTypes.method(a, c, "fromaddress", "fromAddress", "self,address,length");
            NativeTypes.method(a, c, "size_alignment", "sizeAlignment", "self,n", NativeTypes.defaults("n", 1L));
            sealUp(a);
            instanceClass = instanceClass("ArrayInstance", true);
            autoFreeClass = instanceClass("ArrayInstanceAutoFree", false);
            arrayClass = a;
        }
        m.attrs.put("Array", arrayClass);
        m.attrs.put("ArrayInstance", instanceClass);
        m.attrs.put("ArrayInstanceAutoFree", autoFreeClass);
    }

    private static PyClass instanceClass(String name, boolean withFree) {
        Class<?> c = CtypesRawArray.class;
        PyClass k = NativeTypes.define(MODULE, name, null);
        PyRuntime.classAddMethodEx(k, "__new__", c, "instanceNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(k, "__new__", k.methods.get("__new__").function);
        NativeTypes.method(k, c, "__repr__", "instRepr", "self");
        NativeTypes.method(k, c, "__getitem__", "getItem", "self,index");
        NativeTypes.method(k, c, "__setitem__", "setItem", "self,index,value");
        NativeTypes.method(k, c, "__len__", "len", "self");
        NativeTypes.method(k, c, "byptr", "byptr", "self");
        NativeTypes.method(k, c, "itemaddress", "itemAddress", "self,num");
        NativeTypes.method(k, c, "resize", "resize", "self,size");
        NativeTypes.method(k, c, "__buffer__", "buffer", "self,flags");
        if (withFree) NativeTypes.method(k, c, "free", "free", "self");
        PyRuntime.classAddProperty(k, "buffer", c.getName(), "bufferAddress", null);
        PyRuntime.classAddProperty(k, "shape", c.getName(), "shapeOf", null);
        sealUp(k);
        return k;
    }

    private static void sealUp(PyClass k) {
        NativeTypes.noPickle(k, false);
        NativeTypes.finish(k);
        NativeTypes.seal(k);
    }

    // ---- shapes -----------------------------------------------------------------------------------------------------

    /** {@code Array(shape)}: a letter or {@code (shape, n)} (PyPy's {@code unpack_shape_with_length}). */
    public static Object arrayNew(Object cls, Object args, Object kwargs) {
        if (kwargs instanceof PyDict d && !d.isEmpty()) throw new PyException("TypeError", "Array() takes no keyword arguments");
        PyTuple a = (PyTuple) args;
        if (a.items.size() != 1) throw new PyException("TypeError", "Array() takes exactly 1 argument (" + a.items.size() + " given)");
        return shapeFor(a.items.get(0));
    }

    /** The cached Array shape for a letter or a {@code (shape, n)} tuple. */
    static PyInstance shapeFor(Object spec) {
        if (spec instanceof String letter) return letterShape(letter);
        if (!(spec instanceof PyTuple t)) {
            throw new PyException("TypeError", "Array() argument must be a type letter or a (shape, length) tuple, not " + PyRuntime.typeName(spec));
        }
        if (t.items.size() != 2) throw new PyException("ValueError", "expected length 2, got " + t.items.size());
        Object element = t.items.get(0);
        long n = index(t.items.get(1));
        if (n < 0) throw new PyException("ValueError", "negative array length");
        if (!(element instanceof PyInstance e && e.slotValues.get(NativeTypes.STATE) instanceof Sized sized)) {
            throw new PyException("TypeError", "expected a _rawffi shape, got " + PyRuntime.typeName(element));
        }
        if (n == 1 && sized instanceof Shape) return (PyInstance) element;
        return sized.arrayShapes().computeIfAbsent(n, k -> {
            long size;
            try { size = Math.multiplyExact(sized.size(), k); }
            catch (ArithmeticException x) { throw new PyException("OverflowError", "array too large"); }
            return NativeTypes.newInstance(arrayClass, new Shape(null, '\0', size, sized.alignment()));
        });
    }

    static PyInstance letterShape(String letter) {
        CtypesCodes.Code code = CtypesCodes.find(letter);
        if (code == null) throw new PyException("ValueError", "Unknown type letter " + letter);
        return LETTERS.computeIfAbsent(code.letter(), k -> NativeTypes.newInstance(arrayClass, new Shape(code, k, code.size(), code.alignment())));
    }

    private static Shape shape(Object self) { return NativeTypes.state(self, Shape.class, "Array"); }

    /**
     * {@code shape(length, items=None, autofree=False, minsize=0)}; {@code minsize} (pyJVM) is the least number of bytes
     * allocated, for items whose fields reach past their size (see {@code CtypesRawStruct.StructShape.extent}).
     */
    public static Object shapeCall(Object self, Object lengthObj, Object items, Object autofree, Object minsize) {
        Shape s = shape(self);
        long length = index(lengthObj);
        PyInstance inst = allocate((PyInstance) self, s, length, PyRuntime.truth(autofree), index(minsize));
        if (items != null) {
            ArrayList<Object> values = new ArrayList<>();
            for (Object v : PyRuntime.iterable(items)) values.add(v);
            if (values.size() > length) throw new PyException("ValueError", "too many items for specified array length");
            Inst a = inst(inst);
            for (int i = 0; i < values.size(); i++) storeItem(a, i, values.get(i));
        }
        return inst;
    }

    /** A new owned, zeroed array instance of {@code length} items of {@code s}. */
    static PyInstance allocate(PyInstance shapeObj, Shape s, long length, boolean autofree) {
        return allocate(shapeObj, s, length, autofree, 0);
    }

    /** As above, with at least {@code minimum} bytes allocated (the block's size stays the array's). */
    static PyInstance allocate(PyInstance shapeObj, Shape s, long length, boolean autofree, long minimum) {
        if (length < 0) throw new PyException("ValueError", "negative array length");
        long bytes;
        try { bytes = Math.multiplyExact(s.size, length); }
        catch (ArithmeticException x) { throw new PyException("MemoryError", null); }
        CtypesMem mem = CtypesMem.allocate(bytes, Math.max(8, minimum));
        return NativeTypes.newInstance(autofree ? autoFreeClass : instanceClass, new Inst(s, shapeObj, length, mem));
    }

    public static Object shapeRepr(Object self) {
        Shape s = shape(self);
        return "<_rawffi.Array '" + s.itemcode + "' (" + s.size + ", " + s.alignment + ")>";
    }

    /** {@code shape.fromaddress(address, length)}: a borrowed view, never freed by pyJVM. */
    public static Object fromAddress(Object self, Object address, Object lengthObj) {
        Shape s = shape(self);
        long length = index(lengthObj);
        if (length < 0) throw new PyException("ValueError", "negative array length");
        long bytes;
        try { bytes = Math.multiplyExact(s.size, length); }
        catch (ArithmeticException x) { throw new PyException("OverflowError", "array too large"); }
        CtypesMem mem = CtypesMem.borrow(CtypesCodes.truncate(address), bytes, null);
        return NativeTypes.newInstance(instanceClass, new Inst(s, (PyInstance) self, length, mem));
    }

    public static Object sizeAlignment(Object self, Object n) {
        Shape s = shape(self);
        long count = index(n);
        return NativeTypes.tuple(PyRuntime.compact(BigInteger.valueOf(s.size).multiply(BigInteger.valueOf(count))), (long) s.alignment);
    }

    // ---- instances --------------------------------------------------------------------------------------------------

    public static Object instanceNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + NativeTypes.qualName((PyClass) cls) + "' instances");
    }

    static Inst inst(Object self) {
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof Inst a) return a;
        throw new PyException("TypeError", "descriptor requires a '_rawffi.ArrayInstance' object but received '" + PyRuntime.typeName(self) + "'");
    }

    public static Object instRepr(Object self) {
        Inst a = inst(self);
        return "<_rawffi array " + Long.toHexString(a.mem.rawAddress()) + " of length " + a.length + ">";
    }

    public static Object len(Object self) { return inst(self).length; }

    public static Object bufferAddress(Object self) { return CtypesCodes.unsigned64(inst(self).mem.rawAddress()); }

    public static Object shapeOf(Object self) { return inst(self).shapeObj; }

    public static Object free(Object self) {
        inst(self).mem.free();
        return null;
    }

    /** {@code byptr()}: a new length-1 {@code 'P'} array holding this block's address (it keeps this instance alive). */
    public static Object byptr(Object self) {
        Inst a = inst(self);
        long address = a.mem.address();
        PyInstance p = letterShape("P");
        PyInstance result = allocate(p, shape(p), 1, false);
        Inst r = inst(result);
        try { CtypesCodes.storeInt(8, r.mem.address(), address); }
        finally { Reference.reachabilityFence(r.mem); }
        r.keepAlive = self;
        return result;
    }

    public static Object itemAddress(Object self, Object num) {
        Inst a = inst(self);
        long i = index(num);
        return CtypesCodes.unsigned64(a.mem.address() + a.shape.size * i);
    }

    /** {@code resize(size)} (pyJVM extension, CPython's {@code ctypes.resize} rules and texts). */
    public static Object resize(Object self, Object sizeObj) {
        Inst a = inst(self);
        long size = index(sizeObj);
        long minimum = a.shape.size * a.length;
        if (size < minimum) throw new PyException("ValueError", "minimum size is " + minimum);
        a.mem.resize(size);
        return null;
    }

    /** {@code __buffer__(flags)}: a writable byte view of the block (format {@code B}). */
    public static Object buffer(Object self, Object flags) {
        Inst a = inst(self);
        BigInteger f = BuiltinsExtra.rangeIndex(flags);
        if (f.bitLength() > 31) throw new PyException("OverflowError", "buffer flags out of range");
        a.mem.address();   // a freed block exports nothing
        return new PyMemoryView(a.mem);
    }

    public static Object getItem(Object self, Object index) {
        Inst a = inst(self);
        if (index instanceof PySlice s) return getSlice(a, s);
        long num = itemIndex(index);
        a.mem.address();
        if (num < 0 || num >= a.length) throw new PyException("IndexError", null);
        if (a.shape.code == null) throw new PyException("TypeError", "cannot directly read value");
        try { return CtypesCodes.load(a.shape.code, a.mem.address() + a.shape.size * num); }
        finally { Reference.reachabilityFence(a.mem); }
    }

    public static Object setItem(Object self, Object index, Object value) {
        Inst a = inst(self);
        if (index instanceof PySlice s) { setSlice(a, s, value); return null; }
        long num = itemIndex(index);
        a.mem.address();
        if (num < 0 || num >= a.length) throw new PyException("IndexError", null);
        storeItem(a, num, value);
        return null;
    }

    static void storeItem(Inst a, long num, Object value) {
        if (a.shape.code == null) throw new PyException("TypeError", "cannot directly write value");
        // Convert first: __index__/__float__/__bool__ may free or resize this block, so the address is read afterwards.
        Object converted = CtypesCodes.convert(a.shape.code, value);
        try { CtypesCodes.write(a.shape.code, a.mem.address() + a.shape.size * num, converted); }
        finally { Reference.reachabilityFence(a.mem); }
    }

    /** An item index: an int ({@code __index__} accepted) or a slice; anything else is PyPy's TypeError. */
    private static long itemIndex(Object index) {
        BigInteger b;
        try {
            b = BuiltinsExtra.rangeIndex(index);
        } catch (PyException e) {
            if (!e.typeName.equals("TypeError")) throw e;
            throw new PyException("TypeError", "index must be int or slice");
        }
        if (b.bitLength() > 63) return -1;   // out of range either way
        return b.longValue();
    }

    private static long[] decodeSlice(Inst a, PySlice s) {
        if (a.shape.itemcode != 'c') throw new PyException("TypeError", "only 'c' arrays support slicing");
        long start = s.start == null ? 0 : index(s.start);
        long stop = s.stop == null ? a.length : index(s.stop);
        if (s.step != null && index(s.step) != 1) throw new PyException("ValueError", "no step support");
        if (!(0 <= start && start <= stop && stop <= a.length)) throw new PyException("ValueError", "slice out of bounds");
        a.mem.address();
        return new long[]{start, stop};
    }

    private static Object getSlice(Inst a, PySlice s) {
        long[] r = decodeSlice(a, s);
        int n = (int) (r[1] - r[0]);
        byte[] out = new byte[n];
        try { if (n > 0) java.lang.foreign.MemorySegment.copy(CtypesMem.ALL, java.lang.foreign.ValueLayout.JAVA_BYTE, a.mem.address() + r[0], out, 0, n); }
        finally { Reference.reachabilityFence(a.mem); }
        return new PyBytes(out);
    }

    private static void setSlice(Inst a, PySlice s, Object value) {
        long[] r = decodeSlice(a, s);
        if (!(value instanceof PyBytes b)) throw new PyException("TypeError", "a bytes-like object is required, not '" + PyRuntime.typeName(value) + "'");
        if (r[0] + b.data.length != r[1]) throw new PyException("ValueError", "cannot resize array");
        try { if (b.data.length > 0) java.lang.foreign.MemorySegment.copy(b.data, 0, CtypesMem.ALL, java.lang.foreign.ValueLayout.JAVA_BYTE, a.mem.address() + r[0], b.data.length); }
        finally { Reference.reachabilityFence(a.mem); }
    }

    /** A C {@code ssize_t} argument ({@code __index__} accepted): PyPy's {@code int_w}. */
    static long index(Object o) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }
}
