// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.lang.ref.Cleaner;
import java.lang.ref.Reference;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Function;

/**
 * {@code _pyjvm_rawffi.Structure} and its instances (N6 plan 1.5, ticket 5; PyPy's
 * {@code pypy/module/_rawffi/structure.py}), with the libffi descriptor of every structure shape.
 *
 * <p>A shape is made in one of three forms:
 * <ul>
 * <li>{@code Structure(fields, union=0, pack=0)}: PyPy's form. {@code fields} is a list of {@code (name, shape)} or
 * {@code (name, shape, bits)}; the layout is PyPy's {@code size_alignment_pos} (C rules, MSVC bit-field rules on
 * Windows), kept until ticket 13 hands every layout in explicitly.</li>
 * <li>{@code Structure((size, alignment))}: PyPy's opaque form, no fields.</li>
 * <li>{@code Structure(layout=[(name, shape, byte_offset, bit_offset, bit_size)], size=, alignment=, is_union=False)}:
 * the pyJVM extension; Java computes nothing, it checks that every field fits. {@code bit_size} 0 is a plain field;
 * otherwise the field is a bit-field of {@code bit_size} bits at {@code bit_offset} within the storage unit of its
 * type at {@code byte_offset}.</li>
 * </ul>
 * A field shape is a type letter, {@code (structure_shape, 1)} (a nested structure) or {@code (shape, n)} (an array of
 * {@code n} items of {@code shape}). Bit-fields read and write as CPython's {@code cfield.c} does: the storage unit is
 * loaded, the field is extracted (sign-extended for signed types) or replaced with the low {@code bit_size} bits of the
 * value; the mask of a 64-bit field is all ones, never a shift by 64.
 *
 * <p>The descriptor ({@code pyjvm_ffi_struct_type}, the shape's own size and alignment) has the element list CPython's
 * {@code stgdict.c} builds on every lane: one element per field (each bit-field contributes its storage type, a union
 * every member), a nested structure its own descriptor (kept alive by the parent), an array {@code ffi_type_pointer},
 * except that in a structure of at most 16 bytes ({@code MAX_STRUCT_SIZE} on x86-64; on 3.13 measured before the final
 * alignment, as {@code stgdict.c} of 3.13 does) every array is replaced by a struct descriptor of {@code n} copies of
 * its item type. CPython refuses no structure by value on any lane (the refusal in {@code _ctypes.c} is commented
 * out), so every shape has a descriptor. Packed structures get the same element list; on Linux libffi passes them
 * wrongly by value, exactly as CPython does (plan 1.10 C1).
 *
 * <p>Instances give field access by name ({@code __getattr__} / {@code __setattr__}), {@code fieldaddress(name)},
 * {@code buffer}, {@code shape}, {@code byptr()}, {@code free()} (not on {@code StructureInstanceAutoFree}),
 * {@code resize(size)} (pyJVM extension) and a builtin {@code __buffer__} (plan 1.9 B2). A value is converted before
 * the block's address is read, and every raw access is fenced on the block.
 *
 * <p>Test hooks: {@code _ffi_type(shape)} (the address of a letter's libffi type or a structure's descriptor) and
 * {@code _cif_status(restype, argtypes)} (the {@code ffi_status} of {@code pyjvm_ffi_cif_new} for those types, 0 on
 * success; the cif is freed again).
 */
final class CtypesRawStruct {
    private CtypesRawStruct() {}

    private static final String MODULE = "_pyjvm_rawffi";
    private static final boolean WINDOWS = ImportSupport.WINDOWS;
    /** {@code MAX_STRUCT_SIZE} of {@code stgdict.c} on x86-64. */
    private static final long MAX_STRUCT_SIZE = 16;
    /** The letters PyPy accepts for bit-fields ({@code TYPEMAP_NUMBER_LETTERS}). */
    private static final String BIT_LETTERS = "bBhHiIlLqQ?v";

    // ---- descriptors ------------------------------------------------------------------------------------------------

    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-ctypes-descr-cleaner");
        t.setDaemon(true);
        return t;
    });

    /**
     * One structure's libffi descriptor and the array stand-ins it owns. The descriptors of nested structures are
     * kept alive by {@link #children}; the Cleaner action holds only the addresses (never this object).
     */
    static final class Descr {
        final long address;
        final long size;
        final int alignment;
        private final List<Descr> children;

        private Descr(long address, long size, int alignment, List<Descr> children, long[] owned) {
            this.address = address;
            this.size = size;
            this.alignment = alignment;
            this.children = children;
            CLEANER.register(this, new Free(owned));
        }
    }

    private record Free(long[] addresses) implements Runnable {
        @Override public void run() {
            for (long a : addresses) structTypeFree(a);
        }
    }

    /** The descriptor behind each Array shape {@code Array((S, 1))}: an array of structures S. Weak in the shape. */
    private static final Map<CtypesRawArray.Shape, Descr> ARRAY_OF_STRUCT = Collections.synchronizedMap(new WeakHashMap<>());

    /** A structure shape's {@code (shape, n)} array shapes; {@code n == 1} is recorded in {@link #ARRAY_OF_STRUCT}. */
    static final class ArrayShapes extends ConcurrentHashMap<Long, PyInstance> {
        private static final long serialVersionUID = 1L;
        private final transient Descr descr;
        ArrayShapes(Descr descr) { this.descr = descr; }
        @Override public PyInstance computeIfAbsent(Long key, Function<? super Long, ? extends PyInstance> f) {
            PyInstance r = super.computeIfAbsent(key, f);
            if (key == 1L && r.slotValues.get(NativeTypes.STATE) instanceof CtypesRawArray.Shape s) ARRAY_OF_STRUCT.put(s, descr);
            return r;
        }
    }

    // ---- shapes and fields ------------------------------------------------------------------------------------------

    /** One field: its storage (a type letter, a nested structure or an array) and its place. */
    static final class Field {
        final String name;
        final CtypesCodes.Code code;        // a scalar field (also every bit-field)
        final StructShape struct;           // a nested structure
        final Object item;                  // an array field: the item shape object (letter, Array or Structure shape)
        final long count;                   // an array field: the number of items; -1 otherwise
        final long size;
        final int alignment;
        long offset;
        int bitOffset, bitSize;             // bitSize 0: not a bit-field

        Field(String name, CtypesCodes.Code code, StructShape struct, Object item, long count, long size, int alignment) {
            this.name = name;
            this.code = code;
            this.struct = struct;
            this.item = item;
            this.count = count;
            this.size = size;
            this.alignment = alignment;
        }
    }

    /** A Structure shape: its fields, size, alignment and descriptor. */
    static final class StructShape implements CtypesRawArray.Sized {
        final Field[] fields;
        final HashMap<String, Field> byName = new HashMap<>();
        final long size;
        final int alignment;
        final Descr descr;
        final ArrayShapes arrayShapes;
        /** {@code get_ffi_type()}: the {@code alt} FFIType of this shape, made once by {@link CtypesCall#structFfiType}. */
        PyInstance ffiType;
        /**
         * The bytes an instance may reach from its start ({@code Structure(..., extent=)}, at least {@code size}): a
         * union subclass keeps its base's wider fields although CPython gives it the smaller size, so every owned block
         * of this shape is allocated with at least this many bytes (CPython's 16-byte inline buffer covers them).
         */
        long extent;

        StructShape(Field[] fields, long size, int alignment, boolean isUnion) {
            this.fields = fields;
            this.size = size;
            this.extent = size;
            this.alignment = alignment;
            for (Field f : fields) byName.put(f.name, f);
            this.descr = buildDescr(fields, size, alignment, isUnion);
            this.arrayShapes = new ArrayShapes(descr);
        }
        @Override public long size() { return size; }
        @Override public int alignment() { return alignment; }
        @Override public ConcurrentHashMap<Long, PyInstance> arrayShapes() { return arrayShapes; }

        Field field(Object name) {
            if (!(name instanceof String s)) throw new PyException("TypeError", "attribute name must be string, not '" + PyRuntime.typeName(name) + "'");
            Field f = byName.get(s);
            if (f == null) throw new PyException("AttributeError", "C Structure has no attribute " + s);
            return f;
        }
    }

    /** A structure instance: its shape and block. */
    static final class Inst implements CtypesRawArray.Raw {
        final StructShape shape;
        final PyInstance shapeObj;
        final CtypesMem mem;
        Inst(StructShape shape, PyInstance shapeObj, CtypesMem mem) {
            this.shape = shape;
            this.shapeObj = shapeObj;
            this.mem = mem;
        }
        @Override public CtypesMem mem() { return mem; }
    }

    static PyClass structClass, instanceClass, autoFreeClass;

    static synchronized void install(PyModule m) {
        if (structClass == null) {
            Class<?> c = CtypesRawStruct.class;
            PyClass s = NativeTypes.define(MODULE, "Structure", null);
            PyRuntime.classAddMethodEx(s, "__new__", c, "structNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
            PyRuntime.classAddAttr(s, "__new__", s.methods.get("__new__").function);
            NativeTypes.method(s, c, "__call__", "shapeCall", "self,autofree", NativeTypes.defaults("autofree", 0L));
            NativeTypes.method(s, c, "__repr__", "shapeRepr", "self");
            NativeTypes.method(s, c, "fromaddress", "fromAddress", "self,address");
            NativeTypes.method(s, c, "fieldoffset", "fieldOffset", "self,attr");
            NativeTypes.method(s, c, "fieldsize", "fieldSize", "self,attr");
            NativeTypes.method(s, c, "size_alignment", "sizeAlignment", "self,n", NativeTypes.defaults("n", 1L));
            NativeTypes.method(s, c, "get_ffi_type", "getFfiType", "self");
            PyRuntime.classAddProperty(s, "size", c.getName(), "sizeOf", null);
            PyRuntime.classAddProperty(s, "alignment", c.getName(), "alignmentOf", null);
            sealUp(s);
            instanceClass = instanceClass("StructureInstance", true);
            autoFreeClass = instanceClass("StructureInstanceAutoFree", false);
            structClass = s;
        }
        m.attrs.put("Structure", structClass);
        m.attrs.put("StructureInstance", instanceClass);
        m.attrs.put("StructureInstanceAutoFree", autoFreeClass);
        NativeTypes.fn(m, "_ffi_type", (a, k) -> {
            Object[] v = CtypesRawModule.args("_ffi_type", a, k, new String[]{"shape"}, new Object[]{null});
            ArrayList<Object> keep = new ArrayList<>();
            return CtypesCodes.unsigned64(ffiTypeOf(v[0], keep));
        });
        NativeTypes.fn(m, "_cif_status", (a, k) -> {
            Object[] v = CtypesRawModule.args("_cif_status", a, k, new String[]{"restype", "argtypes"}, new Object[]{null, NativeTypes.tuple()});
            return (long) cifStatus(v[0], v[1]);
        });
    }

    private static PyClass instanceClass(String name, boolean withFree) {
        Class<?> c = CtypesRawStruct.class;
        PyClass k = NativeTypes.define(MODULE, name, null);
        PyRuntime.classAddMethodEx(k, "__new__", c, "instanceNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(k, "__new__", k.methods.get("__new__").function);
        NativeTypes.method(k, c, "__repr__", "instRepr", "self");
        NativeTypes.method(k, c, "__getattr__", "getAttr", "self,attr");
        NativeTypes.method(k, c, "__setattr__", "setAttr", "self,attr,value");
        NativeTypes.method(k, c, "fieldaddress", "fieldAddress", "self,attr");
        NativeTypes.method(k, c, "byptr", "byptr", "self");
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

    // ---- Structure(...) ---------------------------------------------------------------------------------------------

    private static final String[] NEW_NAMES = {"shapeinfo", "union", "pack", "layout", "size", "alignment", "is_union", "extent"};

    /** {@code Structure(shapeinfo, union=0, pack=0)} or {@code Structure(layout=..., size=, alignment=, is_union=, extent=)}. */
    public static Object structNew(Object cls, Object args, Object kwargs) {
        Object[] v = CtypesRawModule.args("Structure", ((PyTuple) args).items, kwargs instanceof PyDict d ? d : null,
                NEW_NAMES, new Object[NEW_NAMES.length]);
        StructShape s;
        if (v[3] != null) {
            if (v[0] != null || v[1] != null || v[2] != null) throw new PyException("TypeError", "Structure() takes either shapeinfo or layout=, not both");
            if (v[4] == null || v[5] == null) throw new PyException("TypeError", "Structure(layout=...) needs size= and alignment=");
            s = fromLayout(v[3], CtypesRawArray.index(v[4]), CtypesRawArray.index(v[5]), v[6] != null && PyRuntime.truth(v[6]));
            if (v[7] != null) {
                long extent = CtypesRawArray.index(v[7]);
                if (extent < s.size) throw new PyException("ValueError", "extent must be at least the size");
                s.extent = extent;
            }
        } else {
            if (v[4] != null || v[5] != null || v[6] != null || v[7] != null) throw new PyException("TypeError", "Structure(): size=, alignment=, is_union= and extent= go with layout=");
            if (v[0] == null) throw new PyException("TypeError", "Structure() missing required argument 'shapeinfo' (pos 1)");
            boolean union = v[1] != null && CtypesRawArray.index(v[1]) != 0;
            long pack = v[2] == null ? 0 : CtypesRawArray.index(v[2]);
            if (pack < 0) throw new PyException("ValueError", "_pack_ must be a non-negative integer");
            if (v[0] instanceof PyTuple t) {
                if (t.items.size() != 2) throw new PyException("ValueError", "expected length 2, got " + t.items.size());
                s = opaque(CtypesRawArray.index(t.items.get(0)), CtypesRawArray.index(t.items.get(1)), union);
            } else {
                s = fromFields(v[0], union, pack);
            }
        }
        return NativeTypes.newInstance(structClass, s);
    }

    private static int checkAlignment(long alignment) {
        if (alignment < 0 || alignment > 0xFFFF) throw new PyException("ValueError", "structure alignment must be in range(0, 65536), not " + alignment);
        return (int) alignment;
    }

    private static StructShape opaque(long size, long alignment, boolean union) {
        if (size < 0) throw new PyException("ValueError", "structure size must be non-negative");
        return new StructShape(new Field[0], size, checkAlignment(alignment), union);
    }

    /** The storage of a field shape: a letter, {@code (structure, 1)} or {@code (shape, n)}. */
    static Field fieldType(String name, Object spec) {
        if (spec instanceof String letter) {
            CtypesCodes.Code code = CtypesCodes.find(letter);
            if (code == null) throw new PyException("ValueError", "Unknown type letter " + letter);
            return new Field(name, code, null, null, -1, code.size(), code.alignment());
        }
        if (!(spec instanceof PyTuple t)) {
            throw new PyException("TypeError", "field shape must be a type letter or a (shape, length) tuple, not " + PyRuntime.typeName(spec));
        }
        if (t.items.size() != 2) throw new PyException("ValueError", "expected length 2, got " + t.items.size());
        Object item = t.items.get(0);
        long n = CtypesRawArray.index(t.items.get(1));
        if (n < 0) throw new PyException("ValueError", "negative array length");
        if (item instanceof String letter) item = CtypesRawArray.letterShape(letter);
        if (!(item instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawArray.Sized sized)) {
            throw new PyException("TypeError", "expected a _rawffi shape, got " + PyRuntime.typeName(item));
        }
        if (n == 1 && sized instanceof StructShape st) return new Field(name, null, st, null, -1, st.size, st.alignment);
        long size;
        try { size = Math.multiplyExact(sized.size(), n); }
        catch (ArithmeticException x) { throw new PyException("OverflowError", "array too large"); }
        return new Field(name, null, null, item, n, size, sized.alignment());
    }

    private static String fieldName(Object o) {
        if (!(o instanceof String s)) throw new PyException("TypeError", "structure field name must be string not " + PyRuntime.typeName(o));
        for (int i = 0; i < s.length(); i++) if (s.charAt(i) > 127) throw new PyException("TypeError", "non-ascii field name");
        return s;
    }

    private static void checkBitfield(Field f, long bits) {
        if (f.code == null || BIT_LETTERS.indexOf(f.code.letter()) < 0) throw new PyException("TypeError", "bit fields not allowed for type");
        if (bits <= 0 || bits > f.size * 8) throw new PyException("ValueError", "number of bits invalid for bit field");
    }

    private static void addUnique(HashMap<String, Field> seen, Field f) {
        if (seen.put(f.name, f) != null) throw new PyException("ValueError", "duplicate field name " + f.name);
    }

    /** PyPy's field-list form: unpack the fields, then {@code size_alignment_pos}. */
    private static StructShape fromFields(Object list, boolean union, long pack) {
        ArrayList<Field> fields = new ArrayList<>();
        ArrayList<Long> bits = new ArrayList<>();
        HashMap<String, Field> seen = new HashMap<>();
        for (Object tup : PyRuntime.iterable(list)) {
            ArrayList<Object> l = new ArrayList<>();
            for (Object o : PyRuntime.iterable(tup)) l.add(o);
            if (l.size() < 2 || l.size() > 3) throw new PyException("ValueError", "Expected list of 2- or 3-size tuples");
            Field f = fieldType(fieldName(l.get(0)), l.get(1));
            long b = 0;
            if (l.size() == 3) {
                b = CtypesRawArray.index(l.get(2));
                checkBitfield(f, b);
            }
            addUnique(seen, f);
            fields.add(f);
            bits.add(b);
        }
        return pypyLayout(fields.toArray(new Field[0]), bits, union, pack);
    }

    /** PyPy's {@code size_alignment_pos} ({@code structure.py}), little-endian, MSVC bit-field rules on Windows. */
    private static StructShape pypyLayout(Field[] fields, List<Long> bits, boolean union, long pack) {
        final int no = 0, fresh = 1, cont = 2, expand = 3;
        long size = 0, bitoffset = 0, lastSize = 0;
        int alignment = 1;
        for (int i = 0; i < fields.length; i++) {
            Field f = fields[i];
            long bitsize = bits.get(i);
            int fa = pack > 0 ? (int) Math.min(f.alignment, pack) : f.alignment;
            alignment = Math.max(alignment, fa);
            int kind;
            if (bitsize == 0) {
                kind = no; lastSize = 0; bitoffset = 0;
            } else if (lastSize != 0 && (!WINDOWS || f.size * 8 == lastSize) && f.size * 8 <= lastSize && bitoffset + bitsize <= lastSize) {
                kind = cont;
            } else if (!WINDOWS && lastSize != 0 && f.size * 8 >= lastSize && bitoffset + bitsize <= f.size * 8) {
                kind = expand;
            } else {
                kind = fresh; bitoffset = 0; lastSize = f.size * 8;
            }
            if (union) {
                f.offset = 0;
                size = Math.max(size, f.size);
                continue;
            }
            if (kind == no || kind == fresh) {
                size = roundUp(size, fa);
                f.offset = size;
                size += f.size;
            } else {
                if (kind == expand) { size += f.size - lastSize / 8; lastSize = f.size * 8; }
                f.offset = size - f.size;
            }
            if (kind != no) {
                setBits(f, bitoffset, bitsize);
                bitoffset = kind == fresh ? bitsize : bitoffset + bitsize;
            }
        }
        return new StructShape(fields, roundUp(size, alignment), alignment, union);
    }

    private static long roundUp(long size, long alignment) { return alignment <= 1 ? size : (size + alignment - 1) / alignment * alignment; }

    private static void setBits(Field f, long bitOffset, long bitSize) {
        if (bitOffset < 0 || bitOffset + bitSize > f.size * 8) {
            throw new PyException("ValueError", "bit field '" + f.name + "' does not fit in its storage unit (" + bitOffset + " + " + bitSize + " > " + f.size * 8 + ")");
        }
        f.bitOffset = (int) bitOffset;
        f.bitSize = (int) bitSize;
    }

    /** The explicit form: {@code (name, shape, byte_offset, bit_offset, bit_size)} per field, checked to fit. */
    private static StructShape fromLayout(Object layout, long size, long alignment, boolean union) {
        if (size < 0) throw new PyException("ValueError", "structure size must be non-negative");
        int align = checkAlignment(alignment);
        ArrayList<Field> fields = new ArrayList<>();
        HashMap<String, Field> seen = new HashMap<>();
        for (Object entry : PyRuntime.iterable(layout)) {
            if (!(entry instanceof PyTuple t) || t.items.size() != 5) {
                throw new PyException("TypeError", "layout entries must be (name, shape, byte_offset, bit_offset, bit_size) tuples");
            }
            Field f = fieldType(fieldName(t.items.get(0)), t.items.get(1));
            long offset = CtypesRawArray.index(t.items.get(2));
            long bitOffset = CtypesRawArray.index(t.items.get(3));
            long bitSize = CtypesRawArray.index(t.items.get(4));
            if (offset < 0 || f.size > size || offset > size - f.size) {   // no overflow: size >= 0, f.size >= 0
                throw new PyException("ValueError", "field '" + f.name + "' (offset " + offset + ", size " + f.size + ") does not fit in a structure of size " + size);
            }
            f.offset = offset;
            if (bitSize != 0) {
                checkBitfield(f, bitSize);
                setBits(f, bitOffset, bitSize);
            }
            addUnique(seen, f);
            fields.add(f);
        }
        return new StructShape(fields.toArray(new Field[0]), size, align, union);
    }

    // ---- the descriptor ---------------------------------------------------------------------------------------------

    /** The element list of {@code stgdict.c} (see the class comment), then {@code pyjvm_ffi_struct_type}. */
    private static Descr buildDescr(Field[] fields, long size, int alignment, boolean union) {
        boolean arrays = false;
        long end = 0;
        for (Field f : fields) {
            arrays |= f.count >= 0;
            end = union ? Math.max(end, f.size) : Math.max(end, f.offset + f.size);
        }
        boolean replace = arrays && (LangVersion.atLeast(3, 14) ? size : end) <= MAX_STRUCT_SIZE;
        long[] elements = new long[fields.length];
        ArrayList<Descr> children = new ArrayList<>();
        ArrayList<Long> owned = new ArrayList<>();
        try {
            for (int i = 0; i < fields.length; i++) elements[i] = element(fields[i], replace, children, owned);
            owned.add(0, structType(size, alignment, elements));
        } catch (RuntimeException | Error e) {
            for (long a : owned) structTypeFree(a);
            throw e;
        }
        long[] all = new long[owned.size()];
        for (int i = 0; i < all.length; i++) all[i] = owned.get(i);
        return new Descr(all[0], size, alignment, children, all);
    }

    private static long element(Field f, boolean replace, List<Descr> children, List<Long> owned) {
        if (f.struct != null) {
            children.add(f.struct.descr);
            return f.struct.descr.address;
        }
        if (f.count < 0) return ffiType(f.code.ffi());
        if (!replace) return ffiType(CtypesCodes.FFI_POINTER);
        // an array in a small structure: a struct of `count` items of the item type (CPython's dummy struct)
        long itemType, itemSize;
        int itemAlign;
        Object state = ((PyInstance) f.item).slotValues.get(NativeTypes.STATE);
        Descr d = state instanceof StructShape st ? st.descr : state instanceof CtypesRawArray.Shape s ? ARRAY_OF_STRUCT.get(s) : null;
        if (state instanceof CtypesRawArray.Shape s && s.code != null) {
            itemType = ffiType(s.code.ffi()); itemSize = s.code.size(); itemAlign = s.code.alignment();
        } else if (d != null) {
            children.add(d);
            itemType = d.address; itemSize = d.size; itemAlign = d.alignment;
        } else {   // an array of arrays: the inner array is a pointer, as CPython's array types are
            itemType = ffiType(CtypesCodes.FFI_POINTER); itemSize = 8; itemAlign = 8;
        }
        // Limit (a pyJVM divergence): an array with more than 1024 (MAX_STRUCT_SIZE * 64) items in a struct small
        // enough for the dummy-struct rule raises MemoryError. Only items of size 0 (an empty structure or a
        // zero-length array) can get here with that many, and CPython would build an element list of that length.
        if (f.count > MAX_STRUCT_SIZE * 64) throw new PyException("MemoryError", null);
        long[] items = new long[(int) f.count];
        java.util.Arrays.fill(items, itemType);
        long dummy = structType(f.count * itemSize, itemAlign, items);
        owned.add(dummy);
        return dummy;
    }

    /** {@code pyjvm_ffi_type(code)}: one of libffi's static descriptors. */
    static long ffiType(int code) {
        long p;
        try { p = (long) CtypesNative.type.invokeExact(code); } catch (Throwable t) { throw CtypesNative.rethrow(t); }
        if (p == 0) throw new IllegalStateException("_pyjvm_rawffi: libffi type code " + code + " unknown to the helper");
        return p;
    }

    /** {@code pyjvm_ffi_struct_type(size, alignment, elements, n)}: a NULL-terminated copy of {@code elements}. */
    private static long structType(long size, int alignment, long[] elements) {
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment el = arena.allocate(JAVA_LONG, Math.max(elements.length, 1));
            for (int i = 0; i < elements.length; i++) el.setAtIndex(JAVA_LONG, i, elements[i]);
            long p;
            try { p = (long) CtypesNative.structType.invokeExact(size, (short) alignment, el.address(), (long) elements.length); }
            catch (Throwable t) { throw CtypesNative.rethrow(t); }
            if (p == 0) throw new PyException("MemoryError", null);
            return p;
        }
    }

    private static void structTypeFree(long p) {
        try { CtypesNative.structTypeFree.invokeExact(p); } catch (Throwable t) { throw CtypesNative.rethrow(t); }
    }

    /**
     * The libffi type of a shape: a letter's static type, a Structure shape's (or {@code (structure, 1)}'s)
     * descriptor; {@code None} is void. What owns the descriptor is added to {@code keep}: fence it after native use.
     */
    static long ffiTypeOf(Object spec, List<Object> keep) {
        if (spec == null) return ffiType(CtypesCodes.FFI_VOID);
        if (spec instanceof String letter) {
            CtypesCodes.Code code = CtypesCodes.find(letter);
            if (code == null) throw new PyException("ValueError", "Unknown type letter " + letter);
            return ffiType(code.ffi());
        }
        if (spec instanceof PyTuple t && t.items.size() == 2 && Long.valueOf(1L).equals(t.items.get(1))) spec = t.items.get(0);
        if (spec instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof StructShape s) {
            keep.add(s.descr);
            return s.descr.address;
        }
        throw new PyException("TypeError", "expected a type letter or a Structure shape, got " + PyRuntime.typeName(spec));
    }

    /** {@code _cif_status(restype, argtypes)}: {@code pyjvm_ffi_cif_new} for these types, then the cif freed. */
    private static int cifStatus(Object restype, Object argtypes) {
        ArrayList<Object> keep = new ArrayList<>();
        long rtype = ffiTypeOf(restype, keep);
        ArrayList<Long> atypes = new ArrayList<>();
        for (Object a : PyRuntime.iterable(argtypes)) atypes.add(ffiTypeOf(a, keep));
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment at = arena.allocate(JAVA_LONG, Math.max(atypes.size(), 1));
            for (int i = 0; i < atypes.size(); i++) at.setAtIndex(JAVA_LONG, i, atypes.get(i));
            MemorySegment status = arena.allocate(JAVA_INT);
            long cif;
            try { cif = (long) CtypesNative.cifNew.invokeExact(rtype, at.address(), atypes.size(), -1, status.address()); }
            catch (Throwable t) { throw CtypesNative.rethrow(t); }
            if (cif != 0) {
                try { CtypesNative.cifFree.invokeExact(cif); } catch (Throwable t) { throw CtypesNative.rethrow(t); }
                return 0;
            }
            int s = status.get(JAVA_INT, 0);
            // the helper's STATUS_NO_MEMORY is -1 (rust/pyjvm-ffi/src/lib.rs); 0 with no cif cannot happen
            if (s == 0 || s == -1) throw new PyException("MemoryError", null);
            return s;
        } finally {
            Reference.reachabilityFence(keep);
        }
    }

    // ---- shape methods ----------------------------------------------------------------------------------------------

    private static StructShape shape(Object self) { return NativeTypes.state(self, StructShape.class, "Structure"); }

    public static Object shapeCall(Object self, Object autofree) {
        StructShape s = shape(self);
        boolean auto = CtypesRawArray.index(autofree) != 0;
        CtypesMem mem = CtypesMem.allocate(s.size, Math.max(8, s.extent));
        return NativeTypes.newInstance(auto ? autoFreeClass : instanceClass, new Inst(s, (PyInstance) self, mem));
    }

    public static Object shapeRepr(Object self) {
        StructShape s = shape(self);
        StringBuilder names = new StringBuilder();
        for (int i = 0; i < s.fields.length; i++) names.append(i == 0 ? "" : " ").append('\'').append(s.fields[i].name).append('\'');
        return "<_rawffi.Structure " + names + " (" + s.size + ", " + s.alignment + ")>";
    }

    /** {@code shape.fromaddress(address)}: a borrowed view, never freed by pyJVM. */
    public static Object fromAddress(Object self, Object address) {
        StructShape s = shape(self);
        CtypesMem mem = CtypesMem.borrow(CtypesCodes.truncate(address), s.size, null);
        return NativeTypes.newInstance(instanceClass, new Inst(s, (PyInstance) self, mem));
    }

    public static Object fieldOffset(Object self, Object attr) { return shape(self).field(attr).offset; }

    /** PyPy's {@code fieldsize}: the byte size, or {@code (bit_size << 16) + bit_offset} for a bit-field. */
    public static Object fieldSize(Object self, Object attr) {
        Field f = shape(self).field(attr);
        return f.bitSize != 0 ? ((long) f.bitSize << 16) + f.bitOffset : f.size;
    }

    public static Object sizeAlignment(Object self, Object n) {
        StructShape s = shape(self);
        return NativeTypes.tuple(PyRuntime.compact(BigInteger.valueOf(s.size).multiply(BigInteger.valueOf(CtypesRawArray.index(n)))), (long) s.alignment);
    }

    /** {@code get_ffi_type()}: the {@code alt} FFIType with this shape's descriptor (N6 ticket 7, PyPy {@code interp_rawffi.py:345}). */
    public static Object getFfiType(Object self) { return CtypesCall.structFfiType((PyInstance) self, shape(self)); }

    public static Object sizeOf(Object self) { return shape(self).size; }

    public static Object alignmentOf(Object self) { return (long) shape(self).alignment; }

    // ---- instances --------------------------------------------------------------------------------------------------

    public static Object instanceNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + NativeTypes.qualName((PyClass) cls) + "' instances");
    }

    static Inst inst(Object self) {
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof Inst s) return s;
        throw new PyException("TypeError", "descriptor requires a '_rawffi.StructureInstance' object but received '" + PyRuntime.typeName(self) + "'");
    }

    /** The block's address for a field access: freed owned blocks raise RuntimeError, a NULL view ValueError. */
    private static long base(Inst s) {
        long a = s.mem.address();
        if (a == 0) throw new PyException("ValueError", "NULL pointer access");
        return a;
    }

    public static Object instRepr(Object self) { return "<_rawffi struct " + Long.toHexString(inst(self).mem.rawAddress()) + ">"; }

    public static Object bufferAddress(Object self) { return CtypesCodes.unsigned64(inst(self).mem.rawAddress()); }

    public static Object shapeOf(Object self) { return inst(self).shapeObj; }

    public static Object free(Object self) {
        inst(self).mem.free();
        return null;
    }

    public static Object fieldAddress(Object self, Object attr) {
        Inst s = inst(self);
        Field f = s.shape.field(attr);
        return CtypesCodes.unsigned64(s.mem.address() + f.offset);
    }

    /** {@code byptr()}: a new length-1 {@code 'P'} array holding this block's address (it keeps this instance alive). */
    public static Object byptr(Object self) {
        Inst s = inst(self);
        long address = s.mem.address();
        PyInstance p = CtypesRawArray.letterShape("P");
        PyInstance result = CtypesRawArray.allocate(p, (CtypesRawArray.Shape) p.slotValues.get(NativeTypes.STATE), 1, false);
        CtypesRawArray.Inst r = CtypesRawArray.inst(result);
        try { CtypesCodes.storeInt(8, r.mem.address(), address); }
        finally { Reference.reachabilityFence(r.mem); }
        r.keepAlive = self;
        return result;
    }

    /** {@code resize(size)} (pyJVM extension, CPython's {@code ctypes.resize} rules and texts). */
    public static Object resize(Object self, Object sizeObj) {
        Inst s = inst(self);
        long size = CtypesRawArray.index(sizeObj);
        if (size < s.shape.size) throw new PyException("ValueError", "minimum size is " + s.shape.size);
        s.mem.resize(size);
        return null;
    }

    /** {@code __buffer__(flags)}: a writable byte view of the block (format {@code B}). */
    public static Object buffer(Object self, Object flags) {
        Inst s = inst(self);
        BigInteger f = BuiltinsExtra.rangeIndex(flags);
        if (f.bitLength() > 31) throw new PyException("OverflowError", "buffer flags out of range");
        s.mem.address();   // a freed block exports nothing
        return new PyMemoryView(s.mem);
    }

    /** {@code inst.name}: a scalar field's value (a bit-field extracted); a nested structure or array cannot be read. */
    public static Object getAttr(Object self, Object attr) {
        Inst s = inst(self);
        Field f = s.shape.field(attr);
        if (f.code == null) throw new PyException("TypeError", "cannot directly read value");
        try {
            long address = base(s) + f.offset;
            return wholeUnit(f) ? CtypesCodes.load(f.code, address) : loadBits(f, address);
        } finally {
            Reference.reachabilityFence(s.mem);
        }
    }

    /** {@code inst.name = value}: converted first (Python code may free or resize the block), then written. */
    public static Object setAttr(Object self, Object attr, Object value) {
        Inst s = inst(self);
        Field f = s.shape.field(attr);
        if (f.code == null) throw new PyException("TypeError", "cannot directly write value");
        Object converted = CtypesCodes.convert(f.code, value);
        try {
            long address = base(s) + f.offset;
            if (wholeUnit(f)) CtypesCodes.write(f.code, address, converted);
            else storeBits(f, address, (Long) converted);
        } finally {
            Reference.reachabilityFence(s.mem);
        }
        return null;
    }

    /**
     * Whether a field is read and written as its whole storage unit: plain fields, and bit-fields of {@code ?} and
     * {@code v}, whose CPython getters and setters (bool_get/bool_set, v_get/v_set in cfield.c, 3.13 to 3.15) ignore
     * the bit offset and width: the setter writes the whole unit and the getter takes the truth of the whole unit.
     */
    static boolean wholeUnit(Field f) {
        return f.bitSize == 0 || f.code.kind() == CtypesCodes.Kind.BOOL || f.code.kind() == CtypesCodes.Kind.VBOOL;
    }

    /** CPython's {@code GET_BITFIELD}: shift the field to the top, then back down (arithmetically when signed). */
    static Object loadBits(Field f, long address) {
        long raw = CtypesCodes.loadSigned(f.code.size(), address);
        long v = raw << (64 - f.bitOffset - f.bitSize);   // bitOffset + bitSize <= 64, bitSize >= 1: shifts 0..63
        int down = 64 - f.bitSize;
        return switch (f.code.kind()) {
            case SIGNED, VBOOL -> v >> down;
            case BOOL -> (v >>> down) != 0;
            default -> f.code.size() == 8 ? CtypesCodes.unsigned64(v >>> down) : (Object) (v >>> down);
        };
    }

    /** CPython's {@code SET}: replace the field's bits in the storage unit with the low bits of {@code value}. */
    static void storeBits(Field f, long address, long value) {
        long mask = f.bitSize == 64 ? -1L : (1L << f.bitSize) - 1;
        long current = CtypesCodes.loadSigned(f.code.size(), address);
        current = (current & ~(mask << f.bitOffset)) | ((value & mask) << f.bitOffset);
        CtypesCodes.storeInt(f.code.size(), address, current);
    }
}
