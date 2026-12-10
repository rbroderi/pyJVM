// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;

import java.math.BigInteger;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Methods of int/bool receivers and the static int.from_bytes. */
final class IntMethods {
    private IntMethods() {}

    static final Set<String> NAMES = Set.of("bit_length", "bit_count", "to_bytes", "conjugate", "is_integer", "as_integer_ratio", "__index__", "__int__", "__trunc__", "__floor__", "__ceil__", "__float__", "__truediv__", "__rtruediv__");
    static final Map<String, List<String>> PARAMS = Map.of("to_bytes", List.of("length", "byteorder", "signed"));
    static final Map<String, List<String>> STATIC_PARAMS = Map.of("from_bytes", List.of("bytes", "byteorder", "signed"));

    static Object call(Object obj, String name, Object[] args) {
        BigInteger v = bigInt(obj);
        return switch (name) {
            case "bit_length" -> { requireArgs(name, args, 0); yield (long) v.abs().bitLength(); }
            case "bit_count" -> { requireArgs(name, args, 0); yield (long) v.abs().bitCount(); }
            case "conjugate" -> { requireArgs(name, args, 0); yield obj instanceof Boolean ? (Object) (v.signum() != 0 ? 1L : 0L) : obj; }
            case "is_integer" -> { requireArgs(name, args, 0); yield true; }
            case "as_integer_ratio" -> { requireArgs(name, args, 0); PyTuple t = new PyTuple(); t.items.add(compact(v)); t.items.add(1L); yield t; }
            case "__index__", "__int__", "__trunc__", "__floor__", "__ceil__" -> { requireArgs(name, args, 0); yield compact(v); }
            case "__float__" -> { requireArgs(name, args, 0); yield float_(compact(v)); }
            case "__truediv__", "__rtruediv__" -> {
                requireArgs(name, args, 1);
                Object other = args[0] instanceof PyInstance w && w.payload != null ? w.payload : args[0];
                if (!isIntLike(other)) yield NOT_IMPLEMENTED;
                yield name.equals("__truediv__") ? truediv(obj, other) : truediv(other, obj);
            }
            case "to_bytes" -> toBytes(v, args);
            default -> throw new PyException("AttributeError", "'int' object has no attribute '" + name + "'");
        };
    }

    private static boolean little(Object order) {
        if (!(order instanceof String s) || !(s.equals("little") || s.equals("big"))) throw new PyException("ValueError", "byteorder must be either 'little' or 'big'");
        return s.equals("little");
    }

    private static Object toBytes(BigInteger v, Object[] args) {
        long length = args.length > 0 && args[0] != null ? asIndex(args[0]) : 1;
        boolean little = args.length > 1 && args[1] != null ? little(args[1]) : false;
        if (args.length > 1 && args[1] == null) little(null);
        boolean signed = args.length > 2 && truth(args[2]);
        if (length < 0) throw new PyException("ValueError", "length argument must be non-negative");
        if (v.signum() < 0 && !signed) throw new PyException("OverflowError", "can't convert negative int to unsigned");
        byte[] min = v.toByteArray();                  // minimal two's complement, big-endian
        int significant = signed ? min.length : (min.length > 1 && min[0] == 0 ? min.length - 1 : min.length);
        if (v.signum() == 0) significant = 0;
        if (significant > length) throw new PyException("OverflowError", "int too big to convert");
        byte[] out = new byte[(int) length];
        byte fill = (byte) (v.signum() < 0 ? 0xFF : 0);
        java.util.Arrays.fill(out, fill);
        int copy = Math.min(min.length, out.length);
        System.arraycopy(min, min.length - copy, out, out.length - copy, copy);
        if (little) for (int i = 0, j = out.length - 1; i < j; i++, j--) { byte t = out[i]; out[i] = out[j]; out[j] = t; }
        return new PyBytes(out);
    }

    /** int.from_bytes(bytes, byteorder, *, signed=False). */
    static Object fromBytes(Object[] args) {
        if (args.length < 1) throw new PyException("TypeError", "from_bytes() missing required argument 'bytes' (pos 1)");
        boolean signed = args.length > 2 && truth(args[2]);
        byte[] data;
        if (args[0] instanceof PyBytes b) data = b.data;
        else if (args[0] instanceof PyByteArray ba) data = ba.toByteArray();
        else if (args[0] instanceof PyMemoryView mv) data = LangVersion.atLeast(3, 15) ? IoUtil.bytesLike(mv) : mv.toByteArray();   // Q1 T3: the bytes of the buffer, not the items iteration gives; 3.15 wants a C-contiguous one (BufferError), 3.13 and 3.14 take bytes(view)
        else if (ArrayModule.asArray(NativeSubclass.unwrap(args[0])) != null && !BufferProtocol.exports(args[0])) data = ArrayModule.asArray(NativeSubclass.unwrap(args[0])).toByteArray();
        else if (BufferProtocol.exports(args[0]) && (LangVersion.atLeast(3, 15) || !(((PyInstance) args[0]).payload instanceof PyBytes))) data = LangVersion.atLeast(3, 15) ? BufferProtocol.copy(args[0], BufferProtocol.SIMPLE, true) : BufferProtocol.copy(args[0], BufferProtocol.FULL_RO, false);   // PEP 688, flags measured (C1 ticket 9)
        else {
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            for (Object item : iterable(args[0])) {
                long x = asIndex(item);
                if (x < 0 || x > 255) throw new PyException("ValueError", "bytes must be in range(0, 256)");
                bos.write((int) x);
            }
            data = bos.toByteArray();
        }
        data = data.clone();
        if (args.length > 1 && args[1] != null && little(args[1])) for (int i = 0, j = data.length - 1; i < j; i++, j--) { byte t = data[i]; data[i] = data[j]; data[j] = t; }
        if (data.length == 0) return 0L;
        return compact(signed ? new BigInteger(data) : new BigInteger(1, data));
    }
}
