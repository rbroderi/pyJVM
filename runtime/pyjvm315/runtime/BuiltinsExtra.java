// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Builtins and exception/class-creation helpers that sit outside the main runtime file: divmod, ascii, input,
 * breakpoint, __import__, print() keywords, range() index conversion, matrix multiplication, the
 * ExceptionGroup constructors, exception matching against run-time values, the handled-exception stack behind
 * bare ``raise`` and class-statement ``*bases`` / ``**keywords``.
 */
public final class BuiltinsExtra {
    private BuiltinsExtra() {}

    // ---------- Named builtin functions dispatched from callBuiltin ----------
    static final Set<String> NAMES = Set.of("divmod", "ascii", "breakpoint", "input", "__import__");

    static boolean handles(String name) { return NAMES.contains(name); }

    static Object call(String name, List<Object> args, Map<Object,Object> kwargs) {
        switch (name) {
            case "breakpoint": return breakpoint(args, kwargs);
            case "__import__": return importBuiltin(args, kwargs);
            default: break;
        }
        if (!kwargs.isEmpty()) throw new PyException("TypeError", name + "() takes no keyword arguments");
        switch (name) {
            case "divmod":
                if (args.size() != 2) throw new PyException("TypeError", "divmod expected 2 arguments, got " + args.size());
                return divmod(args.get(0), args.get(1));
            case "ascii":
                if (args.size() != 1) throw new PyException("TypeError", "ascii() takes exactly one argument (" + args.size() + " given)");
                return ascii_(args.get(0));
            default:
                return input(args);
        }
    }

    // ---------- divmod ----------
    static Object divmod(Object a, Object b) {
        if (a instanceof PyInstance || b instanceof PyInstance) {
            Object result = binarySpecial(a, b, "__divmod__", "__rdivmod__", false);
            if (result != NOT_IMPLEMENTED) return result;
        } else if ((isIntLike(a) || a instanceof Double) && (isIntLike(b) || b instanceof Double)) {
            PyTuple out = new PyTuple();
            if (isIntLike(a) && isIntLike(b)) {
                BigInteger x = bigInt(a), y = bigInt(b);
                if (y.signum() == 0) throw new PyException("ZeroDivisionError", "division by zero");
                BigInteger[] qr = x.divideAndRemainder(y);
                if (qr[1].signum() != 0 && qr[1].signum() != y.signum()) {
                    qr[1] = qr[1].add(y);
                    qr[0] = qr[0].subtract(BigInteger.ONE);
                }
                out.items.add(compact(qr[0])); out.items.add(compact(qr[1]));
                return out;
            }
            double vx = number(a), wx = number(b);
            if (wx == 0.0) throw new PyException("ZeroDivisionError", "division by zero");
            double mod = vx % wx;
            double div = (vx - mod) / wx;
            if (mod != 0.0) {
                if ((wx < 0) != (mod < 0)) { mod += wx; div -= 1.0; }
            } else {
                mod = Math.copySign(0.0, wx);
            }
            double floordiv;
            if (div != 0.0) {
                floordiv = Math.floor(div);
                if (div - floordiv > 0.5) floordiv += 1.0;
            } else {
                floordiv = Math.copySign(0.0, vx / wx);
            }
            out.items.add(floordiv); out.items.add(mod);
            return out;
        }
        throw new PyException("TypeError", "unsupported operand type(s) for divmod(): '" + typeName(a) + "' and '" + typeName(b) + "'");
    }

    // ---------- matrix multiplication ----------
    public static Object matmul(Object a, Object b) {
        if (a instanceof PyInstance || b instanceof PyInstance) {
            Object result = binarySpecial(a, b, "__matmul__", "__rmatmul__", false);
            if (result != NOT_IMPLEMENTED) return result;
        }
        throw new PyException("TypeError", "unsupported operand type(s) for @: '" + typeName(a) + "' and '" + typeName(b) + "'");
    }

    public static Object imatmul(Object a, Object b) {
        if (a instanceof PyInstance instance) {
            PyMethod method = instance.cls.lookupMethod("__imatmul__");
            if (method != null) {
                Object value = invoke(instance, method, new Object[]{b});
                if (value != NOT_IMPLEMENTED) return value;
            }
        }
        if (a instanceof PyInstance || b instanceof PyInstance) {
            Object result = binarySpecial(a, b, "__matmul__", "__rmatmul__", false);
            if (result != NOT_IMPLEMENTED) return result;
        }
        throw new PyException("TypeError", "unsupported operand type(s) for @=: '" + typeName(a) + "' and '" + typeName(b) + "'");
    }

    // ---------- range() ----------
    static BigInteger rangeIndex(Object value) {
        value = NativeSubclass.indexValue(value);
        if (isIntLike(value)) return bigInt(value);
        if (value instanceof PyInstance instance) {
            PyMethod method = instance.cls.lookupMethod("__index__");
            if (method != null) {
                Object result = invoke(instance, method, new Object[0]);
                if (!isIntLike(result)) throw new PyException("TypeError", "__index__ returned non-int (type " + typeName(result) + ")");
                return bigInt(result);
            }
        }
        throw new PyException("TypeError", "'" + typeName(value) + "' object cannot be interpreted as an integer");
    }

    static Object rangeCall(List<Object> args, Map<Object,Object> kwargs) {
        if (!kwargs.isEmpty()) throw new PyException("TypeError", "range() takes no keyword arguments");
        if (args.isEmpty()) throw new PyException("TypeError", "range expected at least 1 argument, got 0");
        if (args.size() > 3) throw new PyException("TypeError", "range expected at most 3 arguments, got " + args.size());
        return args.size() == 1 ? range1(args.get(0)) : args.size() == 2 ? range2(args.get(0), args.get(1)) : range3(args.get(0), args.get(1), args.get(2));
    }

    // ---------- print() ----------
    static Object printKw(List<Object> args, Map<Object,Object> kwargs) {
        for (Object key : kwargs.keySet())
            if (!key.equals("sep") && !key.equals("end") && !key.equals("file") && !key.equals("flush"))
                throw new PyException("TypeError", "print() got an unexpected keyword argument '" + key + "'");
        return printCall(new ArrayList<Object>(args), kwargs.get("sep"), kwargs.get("end"), kwargs.get("file"), kwargs.get("flush"));
    }

    static String printSeparator(Object value, String name, String fallback) {
        if (value == null) return fallback;
        if (value instanceof String text) return text;
        throw new PyException("TypeError", name + " must be None or a string, not " + typeName(value));
    }

    @SuppressWarnings("unchecked")
    public static Object printCall(Object argsObj, Object sepObj, Object endObj, Object fileObj, Object flushObj) {
        List<Object> args = (List<Object>) argsObj;
        String sep = printSeparator(sepObj, "sep", " "), end = printSeparator(endObj, "end", "\n");
        Object file = fileObj != null ? fileObj : currentStream("stdout");
        if (file == null) return null; // sys.stdout is None: print() is a no-op
        if (file instanceof PyInstance fi && fi.cls == IoText.cls) {
            StringBuilder out = new StringBuilder();
            for (int i = 0; i < args.size(); i++) {
                if (i != 0) out.append(sep);
                out.append(pyStr(args.get(i)));
            }
            out.append(end);
            if (IoText.fastWrite(file, out.toString())) {
                if (truth(flushObj)) callMethod(file, "flush", new Object[0]);
                return null;
            }
        }
        getattr(file, "write");
        for (int i = 0; i < args.size(); i++) {
            if (i != 0) callMethod(file, "write", new Object[]{sep});
            callMethod(file, "write", new Object[]{pyStr(args.get(i))});
        }
        callMethod(file, "write", new Object[]{end});
        if (truth(flushObj)) callMethod(file, "flush", new Object[0]);
        return null;
    }

    // ---------- sys streams, input(), breakpoint(), __import__ ----------
    static void installSys(PyModule m) {
        m.attrs.put("stdout", IoStd.stdout()); m.attrs.put("stderr", IoStd.stderr()); m.attrs.put("stdin", IoStd.stdin());
        m.attrs.put("__stdout__", IoStd.stdout()); m.attrs.put("__stderr__", IoStd.stderr()); m.attrs.put("__stdin__", IoStd.stdin());
        NativeFunction hook = new NativeFunction("breakpointhook", (a, k) -> defaultBreakpointHook(a, k));
        m.attrs.put("breakpointhook", hook); m.attrs.put("__breakpointhook__", hook);
        ExceptionGroupSupport.installSys(m);
    }

    /** The live ``sys.<name>`` when ``sys`` has been loaded, otherwise the process stream. */
    static Object currentStream(String name) {
        PyModule sys = MODULE_CACHE.get("sys");
        if (sys == null) return IoStd.stream(name);
        if (!sys.attrs.containsKey(name)) throw new PyException("RuntimeError", "lost sys." + name);
        return sys.attrs.get(name);
    }

    static Object input(List<Object> args) {
        if (args.size() > 1) throw new PyException("TypeError", "input expected at most 1 argument, got " + args.size());
        SysExtras.audit("builtins.input", args.isEmpty() ? null : args.get(0));
        Object stdin = currentStream("stdin"), stdout = currentStream("stdout");
        if (stdin == null) throw new PyException("RuntimeError", "input(): lost sys.stdin");
        String prompt = args.isEmpty() ? "" : pyStr(args.get(0));
        if (stdout != null) {
            if (!prompt.isEmpty()) callMethod(stdout, "write", new Object[]{prompt});
            callMethod(stdout, "flush", new Object[0]);
        }
        Object raw = callMethod(stdin, "readline", new Object[0]);
        if (!(NativeSubclass.unwrap(raw) instanceof String text)) throw new PyException("TypeError", "object.readline() returned non-string");
        if (text.isEmpty()) throw new PyException("EOFError", "EOF when reading a line");
        String line = text.endsWith("\n") ? text.substring(0, text.length() - 1) : text;
        SysExtras.audit("builtins.input/result", line);
        return line;
    }

    @SuppressWarnings("unchecked")
    static Object breakpoint(List<Object> args, Map<Object,Object> kwargs) {
        PyModule sys = (PyModule) importNative("sys");
        if (!sys.attrs.containsKey("breakpointhook")) throw new PyException("RuntimeError", "lost sys.breakpointhook");
        return callFunction(sys.attrs.get("breakpointhook"), new ArrayList<Object>(args), new LinkedHashMap<Object,Object>(kwargs));
    }

    /** PYTHONBREAKPOINT as the program sees it: os.environ when posix/nt is loaded, else the process environment. */
    private static String breakpointTarget() {
        PyModule os = ImportSupport.cachedModule("os");   // os.environ, the mapping programs assign to
        if (os != null) {
            Object env = PyRuntime.moduleGetattr(os, "environ");
            Object v = callMethod(env, "get", new Object[]{"PYTHONBREAKPOINT"});
            return NativeSubclass.unwrap(v) instanceof String s ? s : null;
        }
        return System.getenv("PYTHONBREAKPOINT");
    }

    static Object defaultBreakpointHook(List<Object> args, Map<Object,Object> kwargs) {
        String target = breakpointTarget();
        if (target != null && target.equals("0")) return null;
        String module = target == null || target.isEmpty() ? "pdb" : target.contains(".") ? target.substring(0, target.lastIndexOf('.')) : "builtins";
        String attr = target == null || target.isEmpty() ? "set_trace" : target.contains(".") ? target.substring(target.lastIndexOf('.') + 1) : target;
        Object fn;
        try {
            PyTuple from = new PyTuple();
            from.items.add(attr);
            Object mod = ImportSupport.importBuiltin(new ArrayList<Object>(List.of(module, "", "", from, 0L)), new LinkedHashMap<Object,Object>());
            fn = getattr(mod, attr);
        } catch (PyException e) {   // sys.breakpointhook: an unimportable hook is warned about and ignored
            String hookname = target == null || target.isEmpty() ? "pdb.set_trace" : target;
            Object warnings = ImportSupport.importBuiltin(new ArrayList<Object>(List.of("warnings")), new LinkedHashMap<Object,Object>());
            callMethod(warnings, "warn", new Object[]{"Ignoring unimportable $PYTHONBREAKPOINT: \"" + hookname + "\"", builtinType("RuntimeWarning"), 0L});
            return null;
        }
        return callFunction(fn, new ArrayList<Object>(args), new LinkedHashMap<Object,Object>(kwargs));
    }

    static Object importBuiltin(List<Object> args, Map<Object,Object> kwargs) { return ImportSupport.importBuiltin(args, kwargs); }

    // ---------- Exceptions ----------
    static void registerExceptionTypes(Map<String,String> parents) {
        String[][] extra = {
            {"EOFError", "Exception"}, {"SystemError", "Exception"}, {"ReferenceError", "Exception"},
            {"EncodingWarning", "Warning"}, {"BaseExceptionGroup", "BaseException"}, {"ExceptionGroup", "Exception"},
            {"FileExistsError", "OSError"}, {"BrokenPipeError", "ConnectionError"}, {"ConnectionAbortedError", "ConnectionError"},
            {"ConnectionRefusedError", "ConnectionError"}, {"ConnectionResetError", "ConnectionError"},
        };
        for (String[] pair : extra) parents.putIfAbsent(pair[0], pair[1]);
        parents.putIfAbsent("PythonFinalizationError", "RuntimeError");   // 3.13+
        parents.putIfAbsent("_IncompleteInputError", "SyntaxError");      // 3.13+
        if (LangVersion.atLeast(3, 15)) parents.putIfAbsent("ImportCycleError", "ImportError");
    }

    static boolean isGroupType(String type) { return type.equals("ExceptionGroup") || type.equals("BaseExceptionGroup"); }

    public static Object exception1(Object type, Object arg) {
        List<Object> args = new ArrayList<>(); args.add(arg);
        return newException((String) type, args);
    }

    @SuppressWarnings("unchecked")
    public static Object exceptionN(Object type, Object args) { return newException((String) type, (List<Object>) args); }

    static Object newExceptionCall(String type, List<Object> args, Map<Object,Object> kwargs) {
        type = PyRuntime.canonicalBuiltinType(type);
        if (!kwargs.isEmpty()) {
            if (isGroupType(type) && args.size() != 2) return newGroup(type, args);
            if (ImportSupport.isImportErrorType(type)) return ImportSupport.newImportError(type, args, kwargs);
            if (Set.of("SyntaxError", "IndentationError", "TabError", "StopIteration").contains(type))
                throw new PyException("TypeError", type + "() keyword arguments are not supported by this runtime");
            throw new PyException("TypeError", type + "() takes no keyword arguments");
        }
        return newException(type, args);
    }

    static Object newException(String type, List<Object> args) {
        type = PyRuntime.canonicalBuiltinType(type);
        if (isGroupType(type)) return newGroup(type, args);
        if (type.startsWith("Unicode")) { PyExceptionValue u = CodecErrors.fromArgs(type, args); if (u != null) return u; }
        if (args.size() >= 2 && args.size() <= 5 && ImportSupport.OS_ERRORS.contains(type)) return newOSError(type, args);
        if (args.isEmpty()) return new PyExceptionValue(type, null);
        if (args.size() == 1 && args.get(0) != null) return new PyExceptionValue(type, args.get(0));
        PyTuple all = new PyTuple(); all.items.addAll(args);
        return new PyExceptionValue(type, new PyExcArgs(all, null));
    }

    private static int winerrorToInt(long w) {
        if (w < Integer.MIN_VALUE || w > Integer.MAX_VALUE) throw new PyException("OverflowError", "Python int too large to convert to C long");
        return (int) w;
    }

    /** Python int value of an errno argument (bool included, as PyLong_Check), or null when it is not an int. */
    private static Long errnoValue(Object o) {
        if (o instanceof Boolean b) return b ? 1L : 0L;
        if (o instanceof Long l) return l;
        if (o instanceof Integer i) return (long) i;
        return null;
    }

    /**
     * OSError(errno, strerror[, filename[, winerror[, filename2]]]) as CPython's OSError.__new__/__init__: a call of exactly
     * OSError with an int errno yields the errno-mapped subclass; on Windows an int winerror replaces errno by its mapped
     * value; filename and filename2 are removed from args when a filename is given. Subclasses called directly are not remapped.
     */
    private static Object newOSError(String type, List<Object> args) {
        Object errno = args.get(0);
        args = new ArrayList<>(args);
        LinkedHashMap<String,Object> attrs = new LinkedHashMap<>();
        if (ImportSupport.WINDOWS) {
            Object winerror = args.size() >= 4 ? args.get(3) : null;
            Long w = errnoValue(winerror);
            if (w != null) { errno = (long) WindowsNative.errnoOf(winerrorToInt(w)); args.set(0, errno); }
            if (args.size() >= 4) attrs.put("winerror", winerror);
        }
        if (type.equals("OSError")) {
            Long code = errnoValue(errno);
            if (code != null) type = ErrnoModule.osErrorType(code);
        }
        Object filename = args.size() >= 3 ? args.get(2) : null;
        boolean trim = filename != null;
        if (trim && type.equals("BlockingIOError") && errnoValue(filename) != null) {   // the 3rd argument is characters_written
            attrs.put("characters_written", errnoValue(filename));
            filename = null; trim = false;
        }
        attrs.put("errno", errno);
        attrs.put("strerror", args.get(1));
        attrs.put("filename", filename);
        attrs.put("filename2", args.size() >= 5 && filename != null ? args.get(4) : null);   // CPython keeps filename2 only together with a filename
        PyTuple all = new PyTuple();
        all.items.addAll(trim ? args.subList(0, 2) : args);
        return new PyExceptionValue(type, new PyExcArgs(all, null, attrs));
    }

    /**
     * errno/strerror/filename/filename2 of an instance of a user subclass of OSError built with 2..5 arguments, and the
     * trimmed args tuple; subclasses that define __init__ or __new__ are left to them.
     */
    static void initOSErrorFields(PyInstance exc, Object[] args) {
        if (args.length < 2 || args.length > 5 || exc.cls.excOsBase == null) return;
        Object errno = args[0];
        boolean mapped = false;
        if (ImportSupport.WINDOWS) {
            Object winerror = args.length >= 4 ? args[3] : null;
            Long w = errnoValue(winerror);
            if (w != null) { errno = (long) WindowsNative.errnoOf(winerrorToInt(w)); mapped = true; }
            if (args.length >= 4) exc.fields.put("winerror", winerror);
        }
        exc.fields.put("errno", errno);
        exc.fields.put("strerror", args[1]);
        exc.fields.put("filename", args.length >= 3 ? args[2] : null);
        exc.fields.put("filename2", args.length >= 5 && args[2] != null ? args[4] : null);
        if (mapped || args.length >= 3 && args[2] != null) {
            PyTuple t = new PyTuple();
            t.items.add(errno); t.items.add(args[1]);
            if (!(args.length >= 3 && args[2] != null)) for (int i = 2; i < args.length; i++) t.items.add(args[i]);
            exc.fields.put("args", t);
        }
    }

    /** str() of an OSError-derived instance that carries errno/strerror fields, or null. */
    static String osErrorStr(PyInstance exc) {
        if (!exceptionIsSubclass(exc.cls.exceptionBase, "OSError")) return null;
        return osErrorStrFrom(exc.fields);
    }

    /** CPython's OSError.__str__ over the slot map (a missing key is an unset slot); null means "use BaseException.__str__". */
    static String osErrorStrFrom(Map<String,Object> m) {
        Object filename = m.get("filename"), filename2 = m.get("filename2");
        boolean win = ImportSupport.WINDOWS && m.containsKey("winerror");
        boolean hasStr = m.containsKey("strerror"), hasErrno = m.containsKey("errno");
        String head;
        if (win && (filename != null || hasStr)) head = "[WinError " + pyStr(m.get("winerror")) + "] " + pyStr(m.get("strerror"));
        else if (filename != null || hasErrno && hasStr) head = "[Errno " + pyStr(m.get("errno")) + "] " + pyStr(m.get("strerror"));
        else return null;
        if (filename == null) return head;
        return head + ": " + pyRepr(filename) + (filename2 == null ? "" : " -> " + pyRepr(filename2));
    }

    static boolean isOsSlot(PyExceptionValue v, String name) {
        if (!ImportSupport.OS_ERRORS.contains(v.typeName)) return false;
        switch (name) {
            case "errno": case "strerror": case "filename": case "filename2": case "characters_written": return true;
            case "winerror": return ImportSupport.WINDOWS;
            default: return false;
        }
    }

    /** The slot map of a builtin OSError value, created (from the slots implied by args) on first use. */
    static Map<String,Object> osAttrs(PyExceptionValue v) {
        if (v.value instanceof PyExcArgs p && p.attrs != null) return p.attrs;
        PyTuple args = (PyTuple) exceptionArgs(v.value);
        LinkedHashMap<String,Object> m = new LinkedHashMap<>();
        List<Object> items = args.items;
        if (items.size() >= 2 && items.size() <= 5) {
            m.put("errno", items.get(0)); m.put("strerror", items.get(1));
            if (items.size() >= 3) m.put("filename", items.get(2));
            if (items.size() >= 5) m.put("filename2", items.get(4));
            if (ImportSupport.WINDOWS && items.size() >= 4) m.put("winerror", items.get(3));
        }
        v.value = new PyExcArgs(args, v.value instanceof PyExcArgs p ? p.group : null, m);
        return m;
    }

    static void setOsSlot(PyExceptionValue v, String name, Object value) {
        if (name.equals("characters_written") && errnoValue(value) == null)
            throw new PyException("TypeError", "'" + typeName(value) + "' object cannot be interpreted as an integer");
        osAttrs(v).put(name, name.equals("characters_written") ? errnoValue(value) : value);
    }

    static void delOsSlot(PyExceptionValue v, String name) {
        Map<String,Object> m = osAttrs(v);
        if (name.equals("characters_written") && !m.containsKey(name)) throw new PyException("AttributeError", name);
        m.remove(name);
    }

    static boolean isExceptionObject(Object value) {
        return value instanceof PyExceptionValue || value instanceof PyException || value instanceof PyInstance i && i.cls.exceptionBase != null;
    }

    static boolean isPlainException(Object value) {
        return truth(isInstance(value, builtinType("Exception")));
    }

    static PyTuple validatedGroupItems(Object excs) {
        boolean sequence = excs instanceof List<?> || excs instanceof PyTuple || excs instanceof String || excs instanceof PyRange
            || excs instanceof PyBytes || excs instanceof PyByteArray || excs instanceof PyInstance i && i.cls.lookupMethod("__getitem__") != null;
        if (!sequence) throw new PyException("TypeError", "second argument (exceptions) must be a sequence");
        PyTuple items = excs instanceof PyTuple given ? given : new PyTuple();
        if (items != excs) for (Object item : iterable(excs)) items.items.add(item);
        if (items.items.isEmpty()) throw new PyException("ValueError", "second argument (exceptions) must be a non-empty sequence");
        for (int i = 0; i < items.items.size(); i++)
            if (!isExceptionObject(items.items.get(i)))
                throw new PyException("ValueError", "Item " + i + " of second argument (exceptions) is not an exception");
        return items;
    }

    static Object newGroup(String type, List<Object> args) {
        if (args.size() != 2) throw new PyException("TypeError", "BaseExceptionGroup.__new__() takes exactly 2 arguments (" + args.size() + " given)");
        if (!(args.get(0) instanceof String)) throw new PyException("TypeError", "BaseExceptionGroup.__new__() argument 1 must be str, not " + typeName(args.get(0)));
        PyTuple items = validatedGroupItems(args.get(1));
        boolean allPlain = true;
        for (Object item : items.items) if (!isPlainException(item)) { allPlain = false; break; }
        if (type.equals("ExceptionGroup") && !allPlain) throw new PyException("TypeError", "Cannot nest BaseExceptions in an ExceptionGroup");
        if (type.equals("BaseExceptionGroup") && allPlain) type = "ExceptionGroup";
        PyTuple all = new PyTuple(); all.items.addAll(args);
        return new PyExceptionValue(type, new PyExcArgs(all, items));
    }

    /** Group bookkeeping for instances of user subclasses of (Base)ExceptionGroup. */
    static void initGroupInstance(PyInstance instance, Object[] args) {
        if (args.length != 2) throw new PyException("TypeError", "BaseExceptionGroup.__new__() takes exactly 2 arguments (" + args.length + " given)");
        if (!(args[0] instanceof String)) throw new PyException("TypeError", "BaseExceptionGroup.__new__() argument 1 must be str, not " + typeName(args[0]));
        PyTuple items = validatedGroupItems(args[1]);
        if (instance.cls.exceptionBase.equals("ExceptionGroup"))
            for (Object item : items.items) if (!isPlainException(item)) throw new PyException("TypeError", "Cannot nest BaseExceptions in '" + instance.cls.name + "'");
        instance.fields.put("message", args[0]);
        instance.fields.put("exceptions", items);
    }

    static Object exceptionArgs(Object value) {
        if (value instanceof PyExcArgs a) return a.copyArgs();
        PyTuple out = new PyTuple();
        if (value != null) out.items.add(value);
        return out;
    }

    /** ``message`` / ``exceptions`` of an exception group value; MISSING for anything else. */
    static Object groupAttribute(PyExceptionValue exc, String name) {
        if (exc.value instanceof PyExcArgs a && a.group != null) {
            if (name.equals("message")) return a.args.items.get(0);
            if (name.equals("exceptions")) return a.group;
        }
        return MISSING;
    }

    static String exceptionRepr(PyExceptionValue exc) {
        Object value = exc.value;
        List<Object> shown = new ArrayList<>();
        if (value instanceof PyExcArgs a) {
            shown.addAll(a.args.items);
            if (a.group != null && shown.get(1) instanceof List<?>) shown.set(1, new ArrayList<Object>(a.group.items));
        } else if (value != null) {
            shown.add(value);
        }
        StringBuilder out = new StringBuilder(exc.typeName).append('(');
        for (int i = 0; i < shown.size(); i++) {
            if (i != 0) out.append(", ");
            out.append(pyRepr(shown.get(i)));
        }
        return out.append(')').toString();
    }

    public static boolean exceptionMatchesValue(Object throwable, Object type) {
        checkExceptionType(type);
        if (type instanceof PyTuple tuple) {
            for (Object entry : tuple.items) if (exceptionMatchesValue(throwable, entry)) return true;
            return false;
        }
        if (type instanceof PyClass cls && throwable instanceof PyException p && p.instance instanceof PyInstance inst && inst.cls.exceptionBase != null)
            return inst.cls.mro.contains(cls);   // by identity: exception class names repeat across modules
        // Builtin exception types are never PyClass: a class that reuses a builtin's name (multiprocessing's
        // TimeoutError) matches its own instances only (above), not the builtin of the same name
        if (type instanceof PyClass cls && PyRuntime.BUILTIN_EXCEPTION_NAMES.contains(cls.excKey)) return false;
        return exceptionMatches(throwable, type instanceof PyClass cls ? cls.excKey : type);   // excKey: a rename never changes what is caught (C1 ticket 19)
    }

    private static void checkExceptionType(Object type) {
        if (type instanceof PyTuple tuple) {
            for (Object entry : tuple.items) {
                if (entry instanceof PyTuple) throw new PyException("TypeError", "catching classes that do not inherit from BaseException is not allowed");
                checkExceptionType(entry);
            }
            return;
        }
        boolean ok = type instanceof PyBuiltinType bt && exceptionIsSubclass(bt.name, "BaseException")
            || type instanceof PyClass cls && cls.exceptionBase != null;
        if (!ok) throw new PyException("TypeError", "catching classes that do not inherit from BaseException is not allowed");
    }

    // ---------- Handled exception stack (bare raise outside the handler's own function) ----------
    static final ThreadLocal<ArrayList<Object>> HANDLED = ThreadLocal.withInitial(ArrayList::new);

    private static ArrayList<Object> handledStack() {
        ActiveFrame frame = currentLogicalFrame();
        if (frame == null) return HANDLED.get();
        if (frame.handled == null) frame.handled = new ArrayList<>();
        return frame.handled;
    }

    public static void registerCarets(Object filename, Object table) { TracebackFormat.registerCarets((String) filename, (String) table); }

    public static Object excEnter(Object throwable) {
        ArrayList<Object> stack = handledStack();
        long depth = stack.size();
        stack.add(throwable);
        return depth;
    }

    /** except* bodies run with the matched group as the handled exception (sys.exception()). */
    public static void excPush(Object value) { PyException view = ExceptionGroupSupport.throwableFor(value); view.handledView = true; handledStack().add(view); }

    public static void excPopIf(Object value) {
        ArrayList<Object> stack = handledStack();
        if (!stack.isEmpty() && exceptionInstance(stack.get(stack.size() - 1)) == value) stack.remove(stack.size() - 1);
    }

    /** Whether {@code t} is a host failure that stands for a Python exception (ZeroDivisionError, IndexError, KeyError, TypeError, RecursionError). */
    static boolean isForeignPython(Throwable t) {
        return t instanceof ArithmeticException || t instanceof IndexOutOfBoundsException || t instanceof java.util.NoSuchElementException
            || t instanceof ClassCastException || t instanceof IllegalArgumentException || t instanceof StackOverflowError;
    }

    /** Host arithmetic / index failures become real Python exceptions (with a traceback) where a frame or an except clause can observe them. */
    public static Throwable liftForeign(Throwable t) {
        if (isForeignPython(t)) return new PyException(pythonExceptionType(t), exceptionValue(t));
        return t;
    }

    public static Object excDepth() { return (long) handledStack().size(); }

    /** An exception raised while this frame handles another one gets that one as its __context__ (set once, innermost first). */
    public static void attachContext(Object throwable) { attachContext(throwable, currentLogicalFrame()); }

    static void attachContext(Object throwable, ActiveFrame frame) {
        if (!(throwable instanceof PyException p) || frame == null || frame.handled == null || frame.handled.isEmpty()) return;
        if (p.context != null || p.suppressContext || p.reraised) return;
        Object top = frame.handled.get(frame.handled.size() - 1);
        if (top == p) return;
        Object handled = exceptionInstance(top);
        Object own = p.value instanceof PyInstance user && user.cls.exceptionBase != null ? user : p.instance;
        if (handled == own || (own != null && (ExceptionGroupSupport.context(own) != null || ExceptionGroupSupport.suppress(own)))) return;
        p.context = handled;
        if (own != null) ExceptionGroupSupport.setContext(own, handled);
    }

    public static void excLeave(Object depth) {
        ArrayList<Object> stack = handledStack();
        int keep = (int) (long) (Long) depth;
        while (stack.size() > keep) stack.remove(stack.size() - 1);
    }

    /** The exception being handled by the innermost running except clause (any frame), or null. */
    static Object currentHandled() {
        for (ActiveFrame frame : LOGICAL_FRAMES.get())
            if (frame.handled != null && !frame.handled.isEmpty()) return frame.handled.get(frame.handled.size() - 1);
        ArrayList<Object> stack = HANDLED.get();
        return stack.isEmpty() ? null : stack.get(stack.size() - 1);
    }

    public static void reraiseCurrent() {
        Object current = currentHandled();
        if (current == null) throw new PyException("RuntimeError", "No active exception to reraise");
        rethrowThrowable(current);
    }

    // ---------- class statements ----------
    public static void classAddBases(Object cls, Object bases) {
        for (Object base : iterable(bases)) classAddBase(cls, base);
    }

    @SuppressWarnings("unchecked")
    public static void classKwUpdate(Object target, Object other) {
        Map<Object,Object> kwargs = (Map<Object,Object>) target;
        Map<Object,Object> source;
        if (other instanceof Map<?,?> map) source = (Map<Object,Object>) map;
        else if (other instanceof PyInstance && hasattr(other, "keys") == Boolean.TRUE) { source = new LinkedHashMap<>(); dictUpdate(source, other); }
        else throw new PyException("TypeError", "type() argument after ** must be a mapping, not " + typeName(other));
        for (Map.Entry<Object,Object> entry : new ArrayList<>(source.entrySet())) {
            if (!(entry.getKey() instanceof String key)) throw new PyException("TypeError", "keywords must be strings");
            if (kwargs.containsKey(key)) throw new PyException("TypeError", "type() got multiple values for keyword argument '" + key + "'");
            kwargs.put(key, entry.getValue());
        }
    }

    @SuppressWarnings("unchecked")
    public static Object classTakeMetaclass(Object kwargs) {
        return ((Map<Object,Object>) kwargs).remove("metaclass");
    }
}
