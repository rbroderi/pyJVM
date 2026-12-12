// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_CHAR;
import static java.lang.foreign.ValueLayout.JAVA_DOUBLE;
import static java.lang.foreign.ValueLayout.JAVA_FLOAT;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemoryLayout;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.ValueLayout;
import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodType;
import java.util.ArrayList;
import java.util.List;
import pyjvm315.runtime.ExtSignature.Scalar;

/**
 * The direct call path of the pyJVM extension ABI v0.1 (design D6, R2-03): an extension function whose parameters and
 * result are native values instead of handles.
 *
 * <p>The C signature is built from the signature string: {@code extern "C" fn(<expanded parameters>, <out>) -> i32}.
 * Each parameter in signature order: an integer or float as the C scalar, {@code bool} as {@code u8}, {@code str} and
 * {@code bytes} as {@code (*const u8, usize)}, {@code vec<T>} as {@code (*const T, usize)}, {@code opt<T>} as a
 * {@code u8 present} followed by {@code T}'s expansion (zeros when absent). The out parameters: none for {@code unit},
 * {@code *mut T} for a scalar, {@code *mut PjBuf} for {@code str}, {@code bytes} and {@code vec<T>}, and for an
 * {@code opt<T>} result a {@code *mut u8 present} followed by {@code T}'s out.
 *
 * <p>One call: the bound arguments are converted by {@link ExtConvert} (D7) left to right, then, inside an extension
 * frame ({@link ExtAbi#inFrame}, so the function may use the API and set an error), copied into the frame's confined
 * arena (a pointer is never null and is aligned for its element, also for length 0); the downcall goes through one
 * spread {@code MethodHandle}; D5's error rule decides the outcome; on success the out cells are read (a returned
 * {@code PjBuf} only up to its {@code len}), copied to the Java heap and the buffers given back through the module's
 * {@code free_buf(ptr, cap * size_of::<T>(), align_of::<T>())} once on every path, unless {@code cap} is 0 (a failure
 * to free after an earlier error is attached to that error as its context). The out
 * cells are not read after a non-zero status.
 *
 * <p>Unsigned 8- and 16-bit parameters: the Java linker sign-extends a {@code byte} or {@code short}, while the C ABIs
 * of SysV x86-64 and Apple arm64 have the caller zero-extend an unsigned narrow argument (and compilers rely on it; on
 * Windows x64 the callee extends it itself, so the fixture's {@code widen_unsigned} can only fail on a SysV or Apple host, Linux here). So a
 * {@code u16} is passed as a {@code char} (Java's unsigned 16-bit type, zero-extended), and a {@code u8} as an
 * {@code int} holding 0 to 255: the same bits in a register or an 8-byte stack slot. On macos-aarch64 arguments past
 * the eighth general register are packed on the stack at their own size, so there a {@code u8} that goes to the stack
 * is passed as a {@code byte}.
 */
final class ExtDirect {
    private ExtDirect() {}

    private static final Linker LINKER = Linker.nativeLinker();
    /** {@code free_buf(ptr: *mut u8, cap_bytes: usize, align: usize)}. */
    static final FunctionDescriptor FREE_BUF = FunctionDescriptor.ofVoid(ADDRESS, JAVA_LONG, JAVA_LONG);
    /** The most elements one argument or result may have (a Java array's limit). */
    private static final long MAX_ELEMENTS = Integer.MAX_VALUE - 8;
    private static final MethodType SPREAD = MethodType.methodType(Object.class, Object[].class);

    /** How one parameter or result is laid out. */
    private enum Kind { SCALAR, BOOL, TEXT, VEC }

    /** One parameter: where its expansion starts in the C argument list and how it is passed. */
    private record Arg(ExtSignature.Type type, String name, Kind kind, int first, ValueLayout carrier) {}

    private static Kind kind(ExtSignature.Type t) {
        if (t.vec()) return Kind.VEC;
        return switch (t.scalar()) {
            case BOOL -> Kind.BOOL;
            case STR, BYTES -> Kind.TEXT;
            case OBJ -> null;
            default -> Kind.SCALAR;
        };
    }

    /** The layout of one element of a number type (a scalar argument's own, a vec's items, an out cell). */
    static ValueLayout element(Scalar s) {
        return switch (s) {
            case I8, U8 -> JAVA_BYTE;
            case I16, U16 -> JAVA_SHORT;
            case I32, U32 -> JAVA_INT;
            case F32 -> JAVA_FLOAT;
            case F64 -> JAVA_DOUBLE;
            default -> JAVA_LONG;
        };
    }

    /** The layout a scalar argument is passed with (see the class comment for u8 and u16). */
    private static ValueLayout carrier(Scalar s, boolean onAppleStack) {
        if (s == Scalar.U8) return onAppleStack ? JAVA_BYTE : JAVA_INT;
        if (s == Scalar.U16) return JAVA_CHAR;
        return element(s);
    }

    private static boolean appleArm64() {
        try {
            return "macos-aarch64".equals(NativeLoader.platform());
        } catch (NativeLoader.Failure e) {
            return false;
        }
    }

    private static PyException systemError(String text) { return new PyException("SystemError", text); }

    /**
     * The array body of direct-path function {@code fname} of {@code module} at {@code fn}; {@code freeBuf} is the
     * module's {@code free_buf} as a downcall handle of type {@link #FREE_BUF}.
     */
    static NativeFunction.ArrayBody bind(String module, String fname, ExtSignature sig, MemorySegment fn, MethodHandle freeBuf) {
        String qualname = module + "." + fname;
        boolean apple = appleArm64();
        int gp = 0;   // general registers used so far (Apple arm64 has 8 for arguments)
        List<MemoryLayout> layouts = new ArrayList<>();
        Arg[] args = new Arg[sig.params.length];
        for (int i = 0; i < args.length; i++) {
            ExtSignature.Param p = sig.params[i];
            Kind k = kind(p.type());
            if (k == null) {
                throw new PyException("ImportError", "extension module '" + module + "': function " + fname
                    + " uses the type obj on the direct call path (D6 allows it on the handle path only)");
            }
            int first = layouts.size();
            if (p.type().opt()) { layouts.add(JAVA_BYTE); gp++; }
            ValueLayout carrier = null;
            switch (k) {
                case SCALAR -> {
                    Scalar s = p.type().scalar();
                    carrier = carrier(s, apple && !s.isFloat() && gp >= 8);
                    if (!s.isFloat()) gp++;
                    layouts.add(carrier);
                }
                case BOOL -> { carrier = JAVA_BYTE; layouts.add(JAVA_BYTE); gp++; }
                default -> { layouts.add(ADDRESS); layouts.add(JAVA_LONG); gp += 2; }
            }
            args[i] = new Arg(p.type(), p.name(), k, first, carrier);
        }
        int outFirst = layouts.size();
        ExtSignature.Type ret = sig.ret;
        if (ret != null) {
            if (kind(ret) == null) {
                throw new PyException("ImportError", "extension module '" + module + "': function " + fname
                    + " returns the type obj on the direct call path (D6 allows it on the handle path only)");
            }
            if (ret.opt()) layouts.add(ADDRESS);
            layouts.add(ADDRESS);
        }
        FunctionDescriptor fd = FunctionDescriptor.of(JAVA_INT, layouts.toArray(new MemoryLayout[0]));
        MethodHandle spread = LINKER.downcallHandle(fn, fd).asSpreader(Object[].class, layouts.size()).asType(SPREAD);
        Call call = new Call(qualname, sig, args, layouts.size(), outFirst, spread, freeBuf);
        return call::invoke;
    }

    /** One direct-path function, ready to call. */
    private record Call(String qualname, ExtSignature sig, Arg[] args, int width, int outFirst, MethodHandle spread,
                        MethodHandle freeBuf) {

        Object invoke(Object[] slots) {
            // D7, binding done: convert left to right before anything native happens
            Object[] values = new Object[args.length];
            for (int i = 0; i < args.length; i++) values[i] = ExtConvert.arg(args[i].type(), slots[i], sig.fname, args[i].name());
            Object raw = ExtAbi.inFrame(f -> callNative(f, values));
            return sig.ret == null ? null : ExtConvert.result(sig.ret, raw, qualname);
        }

        /** Inside the frame: marshal, call, apply D5's error rule, read the result (a Java value) and free its buffer. */
        private Object callNative(ExtAbi.Frame f, Object[] values) {
            Arena arena = f.arena();
            Object[] c = new Object[width];
            for (int i = 0; i < args.length; i++) marshal(arena, args[i], values[i], c);
            ExtSignature.Type ret = sig.ret;
            MemorySegment present = null, cell = null;
            if (ret != null) {
                int k = outFirst;
                if (ret.opt()) c[k++] = present = arena.allocate(JAVA_BYTE);
                Kind kind = kind(ret);
                cell = kind == Kind.TEXT || kind == Kind.VEC ? arena.allocate(ExtAbi.BUF)
                    : arena.allocate(kind == Kind.BOOL ? JAVA_BYTE : element(ret.scalar()));
                c[k] = cell;
            }
            int status;
            try {
                Object r = (Object) spread.invokeExact(c);
                status = (Integer) r;
            } catch (Throwable t) {
                throw rethrow(t);
            }
            PyException pending = f.pending;
            f.pending = null;
            if (status != 0) {
                if (pending != null) throw pending;
                throw systemError("extension function " + qualname + " returned an error without setting an exception");
            }
            if (ret == null) {
                if (pending != null) throw withPending(pending);
                return null;
            }
            Kind kind = kind(ret);
            boolean buffer = kind == Kind.TEXT || kind == Kind.VEC;
            Object result;
            try {
                if (pending != null) throw withPending(pending);
                // absent: None, but a buffer the extension left in the cell is still freed below
                if (present != null && present.get(JAVA_BYTE, 0) == 0) result = null;
                else result = switch (kind) {
                    case BOOL -> cell.get(JAVA_BYTE, 0) != 0;
                    case SCALAR -> scalar(cell, ret.scalar());
                    default -> copyOut(cell, ret);
                };
            } catch (RuntimeException | Error first) {
                // the buffer is still given back; a failure to free it does not replace the first error
                if (buffer) {
                    try {
                        free(cell, ret);
                    } catch (RuntimeException | Error second) {
                        attach(first, second);
                    }
                }
                throw first;
            }
            if (buffer) free(cell, ret);
            return result;
        }

        /** Keeps {@code first} and records {@code second} on it: as its {@code __context__} when {@code first} is a
         *  fresh Python exception without one, else as a suppressed Java exception. */
        private static void attach(Throwable first, Throwable second) {
            if (first instanceof PyException p && second instanceof PyException s && p.context == null && p.instance == null) {
                p.context = PyRuntime.exceptionInstance(s);
            } else {
                first.addSuppressed(second);
            }
        }

        private PyException withPending(PyException pending) {
            return new PyException("SystemError", "extension function " + qualname + " returned a result with an exception set",
                PyRuntime.exceptionInstance(pending), null, false);
        }

        /** The Java value of a scalar out cell, in the form {@link ExtConvert#result} takes. */
        private static Object scalar(MemorySegment cell, Scalar s) {
            return switch (s) {
                case I8, U8 -> cell.get(JAVA_BYTE, 0);
                case I16, U16 -> cell.get(JAVA_SHORT, 0);
                case I32, U32 -> cell.get(JAVA_INT, 0);
                case F32 -> cell.get(JAVA_FLOAT, 0);
                case F64 -> cell.get(JAVA_DOUBLE, 0);
                default -> cell.get(JAVA_LONG, 0);
            };
        }

        private static ValueLayout elementOf(ExtSignature.Type t) { return t.vec() ? element(t.scalar()) : JAVA_BYTE; }

        /** The returned {@code PjBuf}'s first {@code len} elements, copied to a Java array ({@code byte[]} for str and bytes). */
        private Object copyOut(MemorySegment buf, ExtSignature.Type t) {
            MemorySegment ptr = buf.get(ADDRESS, ExtAbi.offset(ExtAbi.BUF, "ptr"));
            long len = buf.get(JAVA_LONG, ExtAbi.offset(ExtAbi.BUF, "len"));
            long cap = buf.get(JAVA_LONG, ExtAbi.offset(ExtAbi.BUF, "cap"));
            ValueLayout e = elementOf(t);
            String what = "extension function " + qualname + " returned a buffer";
            if (cap != 0 && Long.compareUnsigned(len, cap) > 0) {
                throw systemError(what + " of " + Long.toUnsignedString(len) + " elements with a capacity of " + Long.toUnsignedString(cap));
            }
            if (len < 0 || len > MAX_ELEMENTS) throw systemError(what + " of " + Long.toUnsignedString(len) + " elements, more than the runtime can hold");
            if (len == 0) return emptyArray(e);
            if (ptr.address() == 0) throw systemError(what + " with a null pointer and " + len + " elements");
            // only a vec of items wider than a byte can be misaligned (str and bytes have alignment 1)
            if (e.byteAlignment() > 1 && ptr.address() % e.byteAlignment() != 0) {
                throw systemError(what + " that is not aligned for " + t.scalar().text);
            }
            try {
                MemorySegment data = ptr.reinterpret(len * e.byteSize());
                if (e == JAVA_BYTE) return data.toArray(JAVA_BYTE);
                if (e == JAVA_SHORT) return data.toArray(JAVA_SHORT);
                if (e == JAVA_INT) return data.toArray(JAVA_INT);
                if (e == JAVA_FLOAT) return data.toArray(JAVA_FLOAT);
                if (e == JAVA_DOUBLE) return data.toArray(JAVA_DOUBLE);
                return data.toArray(JAVA_LONG);
            } catch (RuntimeException x) {
                throw systemError(x.getClass().getName() + ": " + x.getMessage());
            }
        }

        private static Object emptyArray(ValueLayout e) {
            if (e == JAVA_FLOAT) return new float[0];
            if (e == JAVA_DOUBLE) return new double[0];
            return switch ((int) e.byteSize()) {
                case 1 -> new byte[0];
                case 2 -> new short[0];
                case 4 -> new int[0];
                default -> new long[0];
            };
        }

        /** Gives a returned buffer back to the extension, unless its {@code cap} is 0 or its pointer null. Called once per
         *  call; a {@code cap} whose byte size overflows is refused before {@code free_buf} is reached. */
        private void free(MemorySegment buf, ExtSignature.Type t) {
            MemorySegment ptr = buf.get(ADDRESS, ExtAbi.offset(ExtAbi.BUF, "ptr"));
            long cap = buf.get(JAVA_LONG, ExtAbi.offset(ExtAbi.BUF, "cap"));
            if (cap == 0 || ptr.address() == 0) return;
            ValueLayout e = elementOf(t);
            long bytes;
            try {
                if (cap < 0) throw new ArithmeticException();
                bytes = Math.multiplyExact(cap, e.byteSize());
            } catch (ArithmeticException x) {
                throw systemError("extension function " + qualname + " returned a buffer with a capacity of " + Long.toUnsignedString(cap)
                    + " elements, which cannot be freed");
            }
            try {
                freeBuf.invokeExact(ptr, bytes, e.byteAlignment());
            } catch (Throwable x) {
                throw rethrow(x);
            }
        }
    }

    /** Puts one converted argument ({@code v}, null for an absent {@code opt}) into the C argument array {@code c}. */
    private static void marshal(Arena arena, Arg a, Object v, Object[] c) {
        int k = a.first();
        if (a.type().opt()) {
            c[k++] = (byte) (v == null ? 0 : 1);
            if (v == null) {
                // absent: zeros for T's expansion
                switch (a.kind()) {
                    case SCALAR, BOOL -> c[k] = zero(a.carrier());
                    default -> { c[k] = MemorySegment.NULL; c[k + 1] = 0L; }
                }
                return;
            }
        }
        switch (a.kind()) {
            case BOOL -> c[k] = (byte) (((Boolean) v) ? 1 : 0);
            case SCALAR -> c[k] = box(a.type().scalar(), a.carrier(), v);
            case TEXT -> {
                byte[] b = (byte[]) v;
                MemorySegment seg = arena.allocate(Math.max(1, b.length));
                MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
                c[k] = seg;
                c[k + 1] = (long) b.length;
            }
            case VEC -> {
                ValueLayout e = element(a.type().scalar());
                int n = java.lang.reflect.Array.getLength(v);
                MemorySegment seg = arena.allocate(e, Math.max(1, n));
                MemorySegment.copy(v, 0, seg, e, 0, n);
                c[k] = seg;
                c[k + 1] = (long) n;
            }
        }
    }

    /** The boxed value of {@code carrier}'s Java type that the spread handle unboxes. */
    private static Object box(Scalar s, ValueLayout carrier, Object v) {
        if (s == Scalar.U8) {
            byte b = (Byte) v;
            return carrier == JAVA_INT ? (Object) (b & 0xFF) : (Object) b;
        }
        if (s == Scalar.U16) return (char) (short) (Short) v;
        return v;   // ExtConvert.arg gives Byte, Short, Integer, Long, Float or Double, the carrier's own type
    }

    private static Object zero(ValueLayout carrier) {
        if (carrier == JAVA_BYTE) return (byte) 0;
        if (carrier == JAVA_SHORT) return (short) 0;
        if (carrier == JAVA_CHAR) return (char) 0;
        if (carrier == JAVA_INT) return 0;
        if (carrier == JAVA_FLOAT) return 0f;
        if (carrier == JAVA_DOUBLE) return 0d;
        return 0L;
    }

    private static RuntimeException rethrow(Throwable t) {
        if (t instanceof RuntimeException r) return r;
        if (t instanceof Error e) throw e;
        return new IllegalStateException(t);
    }
}
