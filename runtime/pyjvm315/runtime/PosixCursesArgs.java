// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * CPython's argument forms for {@code _curses} (N6 curses plan 1.5, ticket 2): the {@code getargs} units the module
 * uses ({@code i}, {@code l}, {@code h}, {@code y}, {@code O}) with their exact texts, the clinic {@code int} and
 * {@code str} converters, the optional-group arity text, and ports of {@code PyCurses_ConvertToChtype},
 * {@code PyCurses_ConvertToCchar_t} and {@code PyCurses_ConvertToString} of each tag. 3.14 and 3.15 have the same
 * converter bodies; 3.13 accepts only one-byte {@code bytes} and words its messages differently.
 */
final class PosixCursesArgs {
    private PosixCursesArgs() {}

    private static final BigInteger LONG_MIN = BigInteger.valueOf(Long.MIN_VALUE), LONG_MAX = BigInteger.valueOf(Long.MAX_VALUE);

    /** A one-character argument: a {@code chtype} ({@code wide == false}) or a code point for the wide functions. */
    record Ch(boolean wide, int value) {}

    /** A string argument: {@code bytes} for the narrow functions, or {@code wide} (a str) for the wide ones. */
    record Str(byte[] bytes, String wide) {}

    // ---- arity and keywords ----------------------------------------------------------------------------------------

    /** {@code PyArg_ParseTuple}'s arity text: {@code fname() takes at least|at most|exactly N argument(s) (M given)}. */
    static void arity(String fname, int given, int min, int max) {
        arityOf(fname + "()", given, min, max);
    }

    /** The same text after {@code who}: {@code fname()}, or {@code function} for a format without a name. */
    private static void arityOf(String who, int given, int min, int max) {
        if (given >= min && given <= max) return;
        int n = given < min ? min : max;
        String how = min == max ? "exactly" : given < min ? "at least" : "at most";
        throw new PyException("TypeError", who + " takes " + how + " " + n + " argument" + (n == 1 ? "" : "s") + " (" + given + " given)");
    }

    /** {@code qualName() takes no keyword arguments} (METH_VARARGS and METH_FASTCALL functions). */
    static void noKwargs(String qualName, Map<Object, Object> kwargs) {
        if (kwargs != null && !kwargs.isEmpty()) throw new PyException("TypeError", qualName + "() takes no keyword arguments");
    }

    /** A METH_O function's single argument: {@code qualName() takes exactly one argument (n given)}, no keywords. */
    static Object one(String qualName, List<Object> args, Map<Object, Object> kwargs) {
        return NativeArgs.one(qualName, args, kwargs);
    }

    /** The default case of a clinic optional group: {@code TypeError: <name> requires <min> to <max> arguments}. */
    static PyException requires(String name, int min, int max) {
        return new PyException("TypeError", name + " requires " + min + " to " + max + " arguments");
    }

    /**
     * The form an optional-group switch picked: {@code form} is the index of the matching format in the list given to
     * {@link #group}, {@code values} its parsed units (as {@link #parseTuple} gives them).
     */
    record Group(int form, Object[] values) {}

    /**
     * A clinic (or hand-written) optional-group switch such as {@code [y, x,] ch, [attr]}: {@code switch
     * (PyTuple_GET_SIZE(args))} with one {@code PyArg_ParseTuple} format per accepted count, in the order of the C
     * {@code case}s, and a {@code default} that raises {@code TypeError(arityText)}. The text is the caller's (it
     * differs by function and lane: {@code requires(...)} gives the clinic form {@code "_curses.window.addch requires 1
     * to 4 arguments"}; 3.13's hand-written ones are {@code "chgat requires 1 to 4 arguments"}, {@code "instr requires 0
     * or 3 arguments"}). The formats are those of the C source, e.g. {@code "O:addch"}, {@code "Ol:addch"},
     * {@code "iiO:addch"}, {@code "iiOl:addch"}; a format without {@code |} accepts exactly its number of units. Keywords
     * are checked by the caller first ({@link #noKwargs}, with the clinic's short name: {@code "newwin() takes no
     * keyword arguments"}), as the generated code does.
     */
    static Group group(List<Object> args, String arityText, String... forms) {
        int n = args.size();
        for (int f = 0; f < forms.length; f++) {
            String form = forms[f];
            int end = terminator(form);
            if (form.lastIndexOf('|', end) < 0 && end == n) return new Group(f, parseTuple(args, form));
        }
        throw new PyException("TypeError", arityText);
    }

    /** The end of the units of a format: the index of its {@code :} or {@code ;}, or its length. */
    private static int terminator(String format) {
        for (int i = 0; i < format.length(); i++) {
            char c = format.charAt(i);
            if (c == ':' || c == ';') return i;
        }
        return format.length();
    }

    /**
     * {@code PyArg_ParseTuple(args, format)} for the units {@code i l h y O} and {@code |}, format {@code "units:fname"}
     * or {@code "units;message"}. The result has one entry per unit; an optional unit that was not given is null. A
     * {@code y} unit gives the bytes. With {@code ;} (derived from getargs.c: the reference builds have no
     * {@code _testcapi} and no {@code ;} format is reachable without a screen) a wrong count is {@code
     * TypeError(message)}, and so is a conversion refusal for which no exception is set yet (here {@code y}'s
     * read-only-buffer case); errors already set (the integer units', {@code y}'s non-buffer and NUL ones) pass
     * unchanged, as {@code seterror} returns early.
     */
    static Object[] parseTuple(List<Object> args, String format) {
        int end = terminator(format);
        boolean message = end < format.length() && format.charAt(end) == ';';
        String tail = end < format.length() ? format.substring(end + 1) : "";
        boolean named = !message && !tail.isEmpty();
        String fname = named ? tail : "function";
        String head = format.substring(0, end);
        String units = head.replace("|", "");
        int bar = head.indexOf('|');
        int min = bar < 0 ? units.length() : bar;
        if (message) {
            // getargs.c vgetargs1: a wrong count with a ';' format is PyErr_SetString(PyExc_TypeError, message)
            if (args.size() < min || args.size() > units.length()) throw new PyException("TypeError", tail);
        } else {
            arityOf(named ? fname + "()" : fname, args.size(), min, units.length());
        }
        Object[] out = new Object[units.length()];
        for (int i = 0; i < args.size(); i++) {
            Object o = args.get(i);
            out[i] = switch (units.charAt(i)) {
                case 'i' -> (long) cInt(o);
                case 'l' -> cLong(o);
                case 'h' -> (long) cShort(o);
                case 'y' -> message ? roBytesWithMessage(tail, o) : roBytes(fname, i + 1, o);
                case 'O' -> o;
                default -> throw new IllegalArgumentException("parseTuple: unit " + units.charAt(i));
            };
        }
        return out;
    }

    /**
     * The {@code y} unit of a {@code ;message} format. Only the read-only-buffer refusal reaches getargs' {@code
     * seterror} with no exception set, so only it becomes {@code TypeError(message)}; a non-buffer object
     * ({@code PyObject_GetBuffer} has set {@code a bytes-like object is required, not 'T'}) and an embedded NUL
     * ({@code ValueError}) keep their errors, as {@code seterror} returns early when one is set (getargs.c).
     */
    private static byte[] roBytesWithMessage(String message, Object o) {
        if (!(NativeSubclass.unwrap(o) instanceof PyBytes) && writableBuffer(o)) throw new PyException("TypeError", message);
        return roBytes("function", 0, o);
    }

    // ---- integers --------------------------------------------------------------------------------------------------

    /** {@code PyLong_AsLong} ({@code __index__} accepted): {@code Python int too large to convert to C long}. */
    static long cLong(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.compareTo(LONG_MIN) < 0 || v.compareTo(LONG_MAX) > 0) throw new PyException("OverflowError", "Python int too large to convert to C long");
        return v.longValue();
    }

    /** The {@code i} unit: {@code PyLong_AsLong}, then {@code signed integer is greater than maximum} / {@code less than minimum}. */
    static int cInt(Object o) {
        long v = cLong(o);
        if (v > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (v < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) v;
    }

    /** The {@code h} unit: {@code PyLong_AsLong}, then {@code signed short integer is greater than maximum} / {@code less than minimum}. */
    static short cShort(Object o) {
        long v = cLong(o);
        if (v > Short.MAX_VALUE) throw new PyException("OverflowError", "signed short integer is greater than maximum");
        if (v < Short.MIN_VALUE) throw new PyException("OverflowError", "signed short integer is less than minimum");
        return (short) v;
    }

    /** The clinic {@code int} converter ({@code PyLong_AsInt}): {@code Python int too large to convert to C int}. */
    static int asInt(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return v.intValue();
    }

    /** An attribute argument (clinic {@code long}, then the C cast to the 32-bit unsigned {@code attr_t}). */
    static int attr(Object o) { return (int) cLong(o); }

    // ---- bytes and str ---------------------------------------------------------------------------------------------

    /**
     * The {@code y} unit (a read-only bytes-like object without NUL): {@code bytes} and its subclasses. Another
     * bytes-like object (bytearray, memoryview, array, a class with {@code __buffer__}) releases its buffer, which
     * {@code y} refuses: {@code fname() argument N must be read-only bytes-like object, not T} ({@code argNo} 0: the
     * {@code PyArg_Parse} form, {@code fname() argument must be ...}); anything else: {@code a bytes-like object is
     * required, not 'T'}; an embedded NUL: {@code ValueError: embedded null byte}.
     */
    static byte[] roBytes(String fname, int argNo, Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof PyBytes b) {
            for (byte x : b.data) if (x == 0) throw new PyException("ValueError", "embedded null byte");
            return b.data;
        }
        if (writableBuffer(o)) {
            throw new PyException("TypeError", fname + "() argument " + (argNo > 0 ? argNo + " " : "")
                + "must be read-only bytes-like object, not " + PyRuntime.typeName(o));
        }
        throw new PyException("TypeError", "a bytes-like object is required, not '" + PyRuntime.typeName(o) + "'");
    }

    /** A bytes-like object other than bytes (bytearray, memoryview, array, a class with {@code __buffer__}). */
    private static boolean writableBuffer(Object o) {
        Object u = NativeSubclass.unwrap(o);
        return u instanceof PyByteArray || u instanceof PyMemoryView || ArrayModule.asArray(u) != null
            || o instanceof PyInstance p && p.cls.lookupMethod("__buffer__") != null;
    }

    /**
     * The clinic {@code str} converter (str subclasses accepted; {@code allowNone}: {@code str(accept={str, NoneType})},
     * None gives null): {@code fname() <argDesc> must be str[ or None], not T}, UTF-8 strictly (a lone surrogate is a
     * UnicodeEncodeError), an embedded NUL is {@code ValueError: embedded null character}. Returns the UTF-8 bytes.
     */
    static byte[] strArg(String fname, String argDesc, Object o, boolean allowNone) {
        if (o == null && allowNone) return null;
        if (!(NativeSubclass.unwrap(o) instanceof String s)) {
            throw new PyException("TypeError", fname + "() " + argDesc + " must be " + (allowNone ? "str or None" : "str")
                + ", not " + (o == null ? "None" : PyRuntime.typeName(o)));
        }
        byte[] b = CodecsCore.encodeUtf8(s, "strict");
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null character");
        return b;
    }

    // ---- the three converters --------------------------------------------------------------------------------------

    private static String expect() {
        return LangVersion.atLeast(3, 14) ? "expect int or bytes or str of length 1, " : "expect bytes or str of length 1, or int, ";
    }

    private static PyException typeError(Object o) {
        return new PyException("TypeError", expect() + "got " + PyRuntime.typeName(o));
    }

    private static PyException strLength(String s) {
        return new PyException("TypeError", expect() + "got a str of length " + s.codePointCount(0, s.length()));
    }

    /** {@code bytes} (subclasses too) of length 1 on every lane; another length is an error on 3.14+ and falls through on 3.13. */
    private static PyBytes oneByte(Object u) {
        if (!(u instanceof PyBytes b)) return null;
        if (b.data.length == 1) return b;
        if (LangVersion.atLeast(3, 14)) throw new PyException("TypeError", expect() + "got a bytes of length " + b.data.length);
        return null;
    }

    /** The C cast {@code (chtype)value} and its check: {@code value} must be a 32-bit unsigned value. */
    private static int chtypeOf(long value) {
        if (value < 0 || value > 0xffffffffL) throw new PyException("OverflowError", "byte doesn't fit in chtype");
        return (int) value;
    }

    /**
     * {@code PyCurses_ConvertToChtype}: an exact {@code int} (bool and int subclasses refused), {@code bytes} of length 1,
     * or a {@code str} of length 1; a code point above 128 is encoded with {@code encoding} (the window's or the screen's)
     * and must give one byte. Result: the {@code chtype} bits.
     */
    static int chtype(String encoding, Object obj) {
        Object u = NativeSubclass.unwrap(obj);
        PyBytes b = oneByte(u);
        if (b != null) return b.data[0] & 0xff;
        if (u instanceof String s) {
            if (s.codePointCount(0, s.length()) != 1) throw strLength(s);
            int cp = s.codePointAt(0);
            if (cp <= 128) return cp;
            byte[] enc = Codecs.encode(s, encoding, "strict");
            if (enc.length != 1) throw new PyException("OverflowError", "byte doesn't fit in chtype");
            return enc[0] & 0xff;
        }
        if (obj instanceof Long l) return chtypeOf(l);
        if (obj instanceof BigInteger bi) {   // PyLong_AsLongAndOverflow: beyond a C long is the same overflow here
            if (bi.bitLength() > 63) throw new PyException("OverflowError", "byte doesn't fit in chtype");
            return chtypeOf(bi.longValue());
        }
        throw typeError(obj);
    }

    /**
     * {@code PyCurses_ConvertToCchar_t} (the {@code HAVE_NCURSESW} branch): a {@code str} of exactly one code point goes
     * to the wide functions; {@code bytes} of length 1 and an exact {@code int} are a {@code chtype} (an int beyond a C
     * long: {@code OverflowError: int doesn't fit in long}).
     */
    static Ch cchar(Object obj) {
        Object u = NativeSubclass.unwrap(obj);
        if (u instanceof String s) {
            if (s.codePointCount(0, s.length()) != 1) throw strLength(s);
            return new Ch(true, s.codePointAt(0));
        }
        PyBytes b = oneByte(u);
        if (b != null) return new Ch(false, b.data[0] & 0xff);
        if (obj instanceof Long l) return new Ch(false, chtypeOf(l));
        if (obj instanceof BigInteger bi) {
            if (bi.bitLength() > 63) throw new PyException("OverflowError", "int doesn't fit in long");
            return new Ch(false, chtypeOf(bi.longValue()));
        }
        throw typeError(obj);
    }

    /**
     * {@code PyCurses_ConvertToString} (the {@code HAVE_NCURSESW} branch, the same on all lanes): a {@code str} for the
     * wide functions ({@code ValueError: embedded null character}), {@code bytes} (subclasses too) for the narrow ones
     * ({@code ValueError: embedded null byte}), else {@code TypeError: expect bytes or str, got T}.
     */
    static Str string(Object obj) {
        Object u = NativeSubclass.unwrap(obj);
        if (u instanceof String s) {
            if (s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
            return new Str(null, s);
        }
        if (u instanceof PyBytes b) {
            for (byte x : b.data) if (x == 0) throw new PyException("ValueError", "embedded null byte");
            return new Str(b.data, null);
        }
        throw new PyException("TypeError", "expect bytes or str, got " + PyRuntime.typeName(obj));
    }
}
