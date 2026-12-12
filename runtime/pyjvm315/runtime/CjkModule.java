// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

/**
 * {@code _cjkcore}: the private native half of {@code _multibytecodec} (the Python half is cjk/_multibytecodec.py).
 * {@code encode}/{@code decode} run a {@link CjkCodec} over a whole buffer applying the error handler exactly as
 * CPython's multibytecodec.c does, and report how much input was consumed (the rest is the pending buffer).
 *
 * <p>The codec state travels in a {@code cell}, a Python list {@code [state, tail]}: {@code state} is the packed
 * {@code state.c[8]} integer, read on entry and written back on exit, also when the call raises; {@code tail} is set
 * to {@code True} when the exception comes from the final "incomplete" error (the object layer then restores its old
 * pending buffer, as {@code MultibyteIncrementalDecoder.decode} does).
 */
final class CjkModule {
    private CjkModule() {}

    static PyModule create() {
        CjkCodec.pairTrunc16 = !LangVersion.atLeast(3, 14);
        PyModule m = new PyModule("_cjkcore", CjkModule.class.getName());
        fn(m, "has", (a, k) -> CjkCodec.forName((String) a.get(0)) != null);
        fn(m, "init", (a, k) -> {
            CjkCodec c = CjkCodec.forName((String) a.get(0));
            return unsigned("d".equals(a.get(1)) ? c.decInit() : c.encInit());
        });
        fn(m, "decreset", (a, k) -> unsigned(CjkCodec.forName((String) a.get(0)).decReset(state(a.get(1)))));
        fn(m, "encreset", (a, k) -> encreset((String) a.get(0), cell(a.get(1))));
        fn(m, "decode", (a, k) -> decode((String) a.get(0), a.get(1), a.get(2), a.get(3), cell(a.get(4))));
        fn(m, "encode", (a, k) -> encode((String) a.get(0), (String) a.get(1), a.get(2), (int) state(a.get(3)), cell(a.get(4))));
        return m;
    }

    private static long state(Object o) { return o instanceof BigInteger b ? b.longValue() : ((Number) o).longValue(); }

    /** The state as a non-negative Python int (CPython reads {@code c[8]} as an unsigned 64-bit value). */
    private static Object unsigned(long v) { return v >= 0 ? (Object) v : BigInteger.valueOf(v).add(BigInteger.ONE.shiftLeft(64)); }

    @SuppressWarnings("unchecked")
    private static List<Object> cell(Object o) { return (List<Object>) o; }

    private static String errorName(Object o) { return o == null ? "strict" : (String) o; }

    private static Object call(String handler, PyExceptionValue exc) {
        return PyRuntime.callFunction(CodecErrors.lookup(handler), new ArrayList<Object>(List.of(exc)), new LinkedHashMap<Object, Object>());
    }

    private static PyException internal() { return new PyException("RuntimeError", "internal codec error"); }

    /** Validates the (replacement, newpos) result of a handler and returns newpos made absolute. */
    private static int newPos(PyTuple t, int len) {
        long p = t.items.get(1) instanceof Long l ? l : t.items.get(1) instanceof BigInteger b ? b.longValue() : 0;
        if (p < 0) p += len;
        if (p < 0 || p > len) throw new PyException("IndexError", "position " + p + " from error handler out of bounds");
        return (int) p;
    }

    private static boolean isIntTuple(Object r, String what) {
        return r instanceof PyTuple t && t.items.size() == 2 && (t.items.get(0) instanceof String || what.equals("e") && t.items.get(0) instanceof PyBytes)
            && (t.items.get(1) instanceof Long || t.items.get(1) instanceof BigInteger);
    }

    /** {@code mode}: 0 not final, 1 final of a stateful decoder (incremental, StreamReader), 2 the one-shot decode (always final). */
    static Object decode(String name, Object data, Object errorsObj, Object modeObj, List<Object> cell) {
        int mode = modeObj instanceof Boolean b ? (b ? 1 : 0) : (int) state(modeObj);
        boolean fin = mode != 0;
        CjkCodec c = CjkCodec.forName(name);
        PyMemoryView.requireContiguous(data);   // Q1b T9
        byte[] d = data instanceof PyByteSequence b ? b.toByteArray() : ((PyBytes) data).toByteArray();
        String errors = errorName(errorsObj);
        long[] st = {state(cell.get(0))};
        boolean tail = false;
        try {
            StringBuilder out = new StringBuilder();
            int pos = 0;
            while (true) {
                CjkCodec.Res r = c.decode(d, pos, fin, st, out);
                if (r.reason == null) return tuple(out.toString(), (long) r.pos);
                if (r.reason == CjkCodec.INTERNAL_REASON) throw internal();
                tail = r.reason == CjkCodec.INCOMPLETE;
                switch (errors) {
                    case "strict" -> throw CodecErrors.decodeError(name, d, r.errStart, r.errEnd, r.reason);
                    case "ignore" -> pos = r.errEnd;
                    case "replace" -> { out.append('�'); pos = r.errEnd; }
                    default -> {
                        Object res = call(errors, CodecErrors.decodeValue(name, d, r.errStart, r.errEnd, r.reason));
                        if (!isIntTuple(res, "d")) throw new PyException("TypeError", "decoding error handler must return (str, int) tuple");
                        PyTuple t = (PyTuple) res;
                        int np = newPos(t, d.length);
                        out.append((String) t.items.get(0));
                        pos = np;
                    }
                }
                // multibytecodec.c:1217-1230 (incremental decoder), :1514-1525 (StreamReader): the final incomplete
                // error is handled once, outside the feed loop (decoder_feed_buffer breaks on MBERR_TOOFEW); whatever
                // the handler's position leaves unread becomes pending. The one-shot decode (:700-712, mode 2) loops.
                if (tail && mode == 1) { tail = false; return tuple(out.toString(), (long) pos); }
                tail = false;
            }
        } finally {
            cell.set(0, unsigned(st[0]));
            cell.set(1, tail);
        }
    }

    static Object encode(String name, String text, Object errorsObj, int flags, List<Object> cell) {
        CjkCodec c = CjkCodec.forName(name);
        int[] cps = text.codePoints().toArray();
        String errors = errorName(errorsObj);
        long[] st = {state(cell.get(0))};
        try {
            CjkCodec.Bytes out = new CjkCodec.Bytes();
            if (cps.length == 0 && (flags & CjkCodec.RESET) == 0) return tuple(new PyBytes(new byte[0]), 0L);
            int pos = 0;
            while (true) {
                CjkCodec.Res r = c.encode(cps, pos, flags, st, out);
                if (r.reason == null) return tuple(new PyBytes(out.toArray()), (long) r.pos);
                if (r.reason == CjkCodec.INTERNAL_REASON) throw internal();
                switch (errors) {
                    case "strict" -> throw CodecErrors.raise(CodecErrors.encodeValue(name, text, r.errStart, r.errEnd, r.reason));
                    case "ignore" -> pos = r.errEnd;
                    case "replace" -> { replaceChar(c, out, st); pos = r.errEnd; }
                    default -> {
                        Object res = call(errors, CodecErrors.encodeValue(name, text, r.errStart, r.errEnd, r.reason));
                        if (!isIntTuple(res, "e")) throw new PyException("TypeError", "encoding error handler must return (str, int) tuple");
                        PyTuple t = (PyTuple) res;
                        if (t.items.get(0) instanceof PyBytes pb) for (byte b : pb.toByteArray()) out.put(b);
                        else replacement(c, name, (String) t.items.get(0), out, st);
                        pos = newPos(t, cps.length);
                    }
                }
            }
        } finally {
            cell.set(0, unsigned(st[0]));
            cell.set(1, false);
        }
    }

    /** {@code ENCODER_RESET} on the state in {@code cell}: the bytes it writes (the state is written back). */
    static Object encreset(String name, List<Object> cell) {
        CjkCodec c = CjkCodec.forName(name);
        long[] st = {state(cell.get(0))};
        CjkCodec.Bytes out = new CjkCodec.Bytes();
        try {
            c.encReset(out, st);
            return new PyBytes(out.toArray());
        } finally {
            cell.set(0, unsigned(st[0]));
        }
    }

    /** The {@code replace} handler of {@code multibytecodec_encerror}: {@code "?"} encoded with no flags, else a raw {@code ?}. */
    private static void replaceChar(CjkCodec c, CjkCodec.Bytes out, long[] st) {
        CjkCodec.Res r = c.encode(new int[]{'?'}, 0, 0, st, out);
        if (r.reason != null || r.pos != 1) out.put('?');
    }

    /**
     * A handler's {@code str} result: encoded strictly with {@code MBENC_FLUSH} only (no reset, as
     * {@code multibytecodec_encerror} does); an unencodable character in it is an error of its own.
     */
    private static void replacement(CjkCodec c, String name, String repl, CjkCodec.Bytes out, long[] st) {
        int[] cps = repl.codePoints().toArray();
        if (cps.length == 0) return;
        CjkCodec.Res r = c.encode(cps, 0, CjkCodec.FLUSH, st, out);
        if (r.reason == CjkCodec.INTERNAL_REASON) throw internal();
        if (r.reason != null) throw CodecErrors.raise(CodecErrors.encodeValue(name, repl, r.errStart, r.errEnd, r.reason));
    }
}
