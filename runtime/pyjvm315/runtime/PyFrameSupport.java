// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.lang.reflect.Field;
import java.util.ArrayDeque;
import java.util.Iterator;
import java.util.LinkedHashMap;

/** Python-visible frame objects built over the logical frame stack (sys._getframe, f_back, gi_frame, ...). */
final class PyFrameSupport {
    private PyFrameSupport() {}

    private static final java.util.concurrent.ConcurrentHashMap<String, PyCode> CODES = new java.util.concurrent.ConcurrentHashMap<>();
    static PyCode codeOf(ActiveFrame a) {
        return CODES.computeIfAbsent(a.name + "\0" + a.filename + "\0" + a.firstlineno, k -> new PyCode(a.name, a.filename, a.firstlineno));
    }

    /** The frame object of an active frame (created on first use, then shared so f_trace and identity persist). */
    static PyFrame frameFor(ActiveFrame a) {
        PyFrame f = a.pyFrame;
        if (f == null) {
            f = new PyFrame(codeOf(a), a.locals);
            f.active = a;
            a.pyFrame = f;
        }
        return f;
    }

    /** Frame objects for the whole logical stack, linked through f_back; returns the innermost. */
    static PyFrame captureChain() {
        ArrayDeque<ActiveFrame> stack = LOGICAL_FRAMES.get();
        PyFrame inner = null, previous = null;
        for (Iterator<ActiveFrame> it = stack.iterator(); it.hasNext(); ) {
            PyFrame f = frameFor(it.next());
            if (previous != null) previous.back = f; else inner = f;
            previous = f;
        }
        if (previous != null) previous.back = null;
        return inner;
    }

    /** sys._current_frames(): {thread id: innermost frame} for every thread that is running Python code. */
    static Object currentFrames() {
        PyDict out = new PyDict();
        Thread me = Thread.currentThread();
        for (java.util.Map.Entry<Thread, ArrayDeque<ActiveFrame>> e : FRAME_STACKS.entrySet()) {
            ArrayDeque<ActiveFrame> stack = e.getKey() == me ? LOGICAL_FRAMES.get() : e.getValue();
            ActiveFrame[] frames;
            try { frames = stack.toArray(new ActiveFrame[0]); } catch (RuntimeException racing) { continue; }
            PyFrame inner = null, previous = null;
            for (ActiveFrame a : frames) {
                if (a == null) continue;
                PyFrame f = frameFor(a);
                if (previous != null) previous.back = f; else inner = f;
                previous = f;
            }
            if (previous != null) previous.back = null;
            if (inner != null) out.put(e.getKey().threadId(), inner);
        }
        return out;
    }

    static Object getFrame(Object depthObj) {
        long depth = depthObj == null ? 0 : ((Number) depthObj).longValue();
        PyFrame f = captureChain();
        for (long i = 0; i < depth && f != null; i++) f = f.back;
        if (f == null) throw new PyException("ValueError", "call stack is not deep enough");
        return f;
    }

    /** Frame object of a suspended or running generator; None once it has finished. */
    static Object generatorFrame(PyGenerator g) {
        if (g.finished) return null;
        ActiveFrame a = g.logicalFrame();
        PyFrame f = frameFor(a);
        boolean running = false;
        for (ActiveFrame on : LOGICAL_FRAMES.get()) if (on == a) { running = true; break; }
        if (running) captureChain(); else f.back = null;
        return f;
    }

    static Object generatorAttr(PyGenerator g, String name) {
        return switch (name) {
            case "gi_frame" -> generatorFrame(g);
            case "gi_running" -> g.running;
            case "__name__" -> g.pyName;
            case "__qualname__" -> g.pyQualname;
            default -> g.function != null ? currentCode(g.function) : codeOf(g.logicalFrame());
        };
    }

    static Object coroutineAttr(PyCoroutine c, String name) {
        return switch (name) {
            case "cr_frame" -> coroutineFrame(c);
            case "cr_running" -> false;
            case "__name__" -> c.pyName;
            case "__qualname__" -> c.pyQualname;
            default -> c.function != null ? currentCode(c.function) : new PyCode(c.displayName, "", 0);
        };
    }

    static Object asyncGeneratorAttr(PyAsyncGenerator a, String name) {
        return switch (name) {
            case "__name__" -> a.pyName;
            case "__qualname__" -> a.pyQualname;
            default -> generatorAttr(a.frame, name.replace("ag_", "gi_"));
        };
    }

    private static final java.util.Set<String> SUSPENDABLE_READONLY = java.util.Set.of(
        "gi_code", "gi_frame", "gi_running", "gi_suspended", "gi_yieldfrom",
        "cr_code", "cr_frame", "cr_running", "cr_suspended", "cr_await", "cr_origin",
        "ag_code", "ag_frame", "ag_running", "ag_suspended", "ag_await");

    /** Assignment to an attribute of a generator, coroutine or async generator: __name__ and __qualname__ take a str, the
     *  gi_/cr_/ag_ attributes are read-only (CPython's texts). Returns false for any other name. */
    static boolean setSuspendableAttr(Object obj, String name, Object value) {
        if (name.equals("__name__") || name.equals("__qualname__")) {
            String text = value instanceof String s ? s : value instanceof PyInstance pi && pi.payload instanceof String s ? s : null;
            if (text == null) throw new PyException("TypeError", name + " must be set to a string object");
            boolean qual = name.equals("__qualname__");
            if (obj instanceof PyGenerator g) { if (qual) g.pyQualname = text; else g.pyName = text; }
            else if (obj instanceof PyCoroutine c) { if (qual) c.pyQualname = text; else c.pyName = text; }
            else { PyAsyncGenerator a = (PyAsyncGenerator) obj; if (qual) a.pyQualname = text; else a.pyName = text; }
            return true;
        }
        if (!SUSPENDABLE_READONLY.contains(name)) return false;
        String kind = obj instanceof PyGenerator ? "generator" : obj instanceof PyCoroutine ? "coroutine" : "async_generator";
        String prefix = obj instanceof PyGenerator ? "gi_" : obj instanceof PyCoroutine ? "cr_" : "ag_";
        if (!name.startsWith(prefix)) return false;
        if (name.equals("cr_origin") || name.equals("ag_running")) throw new PyException("AttributeError", "readonly attribute");   // plain READONLY members in CPython
        throw new PyException("AttributeError", "attribute '" + name + "' of '" + kind + "' objects is not writable");
    }

    /** A generator or async generator made by calling {@code function} starts with the function's current __name__/__qualname__
     *  (as CPython copies them at creation), so a reassigned name shows on the new object. */
    static void adoptFunctionNames(Object produced, PyFunction function) {
        String name = function.metadata.get("__name__") instanceof String s ? s : null;
        String qual = function.metadata.get("__qualname__") instanceof String s ? s : null;
        if (produced instanceof PyGenerator g) { if (name != null) g.pyName = name; if (qual != null) g.pyQualname = qual; }
        else if (produced instanceof PyAsyncGenerator a) { if (name != null) a.pyName = name; if (qual != null) a.pyQualname = qual; }
    }

    static Object coroutineFrame(PyCoroutine c) {
        PyCoroutine target = c;
        while (target.adopted != null) target = target.adopted;
        if (target.finished || target.closed) return null;
        if (target.frame != null) return generatorFrame(target.frame);
        ActiveFrame placeholder = new ActiveFrame(target.displayName, target.function.filename, target.function.firstlineno);
        PyFrame f = new PyFrame(codeOf(placeholder), placeholder.locals);
        f.active = placeholder;
        return f;
    }

    // Whether a frame owner class has __py_globals, computed once per class (no reflective lookup on each read).
    private static final ClassValue<Boolean> HAS_PY_GLOBALS = new ClassValue<>() {
        @Override protected Boolean computeValue(Class<?> c) {
            try { c.getField("__py_globals"); return Boolean.TRUE; } catch (NoSuchFieldException e) { return Boolean.FALSE; }
        }
    };

    private static boolean hasPyGlobals(Class<?> c) {
        return HAS_PY_GLOBALS.get(c);
    }

    /** True for a native method's frame owner (a runtime class without __py_globals): CPython has no frame there. */
    static boolean nativeOwner(Object owner) {
        return owner instanceof Class<?> c && !hasPyGlobals(c);
    }

    static Object globalsOf(PyFrame frame) {
        return frame.active != null ? globalsOf(frame.active) : globalsOf(null, frame.owner);
    }

    static Object globalsOf(ActiveFrame a) {
        return a == null ? globalsOf(null, null) : globalsOf(a.namespace, a.owner);
    }

    private static Object globalsOf(java.util.Map<Object, Object> namespace, Object owner) {
        // A native method's frame (classAddMethodEx, filename "<native>") is owned by a runtime class without
        // __py_globals: CPython has no frame there at all, so f_globals is an empty dict rather than an error
        // (traceback.walk_stack / asyncio debug mode read it on every frame). globals() itself is unchanged.
        if (nativeOwner(owner)) return new LinkedHashMap<Object, Object>();
        if (owner != null) return Namespaces.globalsOfOwner(owner);   // the live module dict: f_globals is globals()
        LinkedHashMap<Object, Object> m = new LinkedHashMap<>();
        if (namespace != null) { m.putAll(namespace); return m; }
        return m;
    }

    static Object frameAttr(PyFrame frame, String name) {
        return switch (name) {
            case "f_code" -> frame.code;
            case "f_locals" -> frame.active != null && frame.active.name.equals("<module>") && (frame.active.namespace != null || frame.active.owner != null)
                ? (frame.active.namespace != null ? frame.active.namespace : globalsOf(frame.active)) : frame.locals;   // a module's locals are its namespace (its globals)
            case "f_back" -> frame.back;
            case "f_lineno" -> frame.lineno();
            case "f_globals" -> globalsOf(frame);
            case "f_trace" -> frame.trace;
            case "f_lasti" -> 0L;
            case "f_trace_lines" -> Boolean.TRUE;   // line events are always delivered
            case "f_trace_opcodes" -> Boolean.FALSE;   // there are no CPython opcodes to trace
            default -> throw new PyException("AttributeError", "frame has no attribute '" + name + "'");
        };
    }

    static void setFrameAttr(PyFrame frame, String name, Object value) {
        if (name.equals("f_trace")) {
            frame.trace = value;
            if (frame.active != null) frame.active.localTrace = value;
            return;
        }
        if (name.equals("f_trace_lines") || name.equals("f_trace_opcodes")) {
            boolean wanted = PyRuntime.truth(value);
            boolean lines = name.equals("f_trace_lines");
            if (wanted != lines) throw new PyException("NotImplementedError", lines
                ? "pyJVM always delivers line trace events: frame.f_trace_lines cannot be set to False"
                : "pyJVM compiles Python to JVM bytecode and has no CPython opcodes: frame.f_trace_opcodes cannot be set to True");
            return;
        }
        throw new PyException("AttributeError", "readonly attribute");
    }

    /** The code object of a function: created on first access and kept, so f.__code__ is f.__code__. */
    static PyCode codeOf(PyFunction f) {
        PyCode c = f.code;
        if (c == null) {
            c = new PyCode(f.displayName, f.filename, f.firstlineno);
            c.function = f;
            f.code = c;
        }
        return c;
    }

    /** co_flags of a function (CPython 3.13 bits; the docstring and class-body bits exist from 3.14). */
    static long functionFlags(PyFunction f) {
        long flags = 3;
        if (f.asyncGeneratorMode) flags |= 0x200; else if (f.asyncMode) flags |= 0x80; else if (f.isGenerator) flags |= 0x20;
        if (f.vararg != null) flags |= 0x4;
        if (f.kwarg != null) flags |= 0x8;
        if (f.nestedScope) flags |= 0x10;
        if (LangVersion.atLeast(3, 14)) {
            if (f.docAtDef) flags |= 0x4000000L;
            if (f.methodScope) flags |= 0x8000000L;
        }
        return flags;
    }

    /** The code object a function currently answers for __code__: the one assigned to it (types.coroutine does), else its own. */
    static PyCode currentCode(PyFunction f) {
        return f.attrs.get("__code__") instanceof PyCode c ? c : codeOf(f);
    }

    /** A generator whose function was passed through types.coroutine (code.replace(co_flags=... | CO_ITERABLE_COROUTINE)) may be awaited. */
    static boolean isIterableCoroutine(PyGenerator g) {
        PyFunction f = g.function;
        return f != null && f.attrs.get("__code__") instanceof PyCode c && c.flagsOverride != null && (c.flagsOverride & 0x100) != 0;
    }

    private static PyTuple namesTuple(java.util.List<String> names) {
        PyTuple out = new PyTuple();
        out.items.addAll(names);
        return out;
    }

    /** The attributes a function's code object answers from the function; null for the others. */
    private static Object functionCodeAttr(PyFunction f, String name) {
        switch (name) {
            case "co_flags": return functionFlags(f);
            case "co_qualname": return f.defQualname != null ? f.defQualname : f.displayName;
            case "co_argcount": return (long) (f.posonly.size() + f.poskw.size());
            case "co_posonlyargcount": return (long) f.posonly.size();
            case "co_kwonlyargcount": return (long) f.kwonly.size();
            case "co_varnames": case "co_nlocals": {
                java.util.ArrayList<String> names = new java.util.ArrayList<>(f.posonly);
                names.addAll(f.poskw); names.addAll(f.kwonly);
                if (f.vararg != null) names.add(f.vararg);
                if (f.kwarg != null) names.add(f.kwarg);
                return name.equals("co_nlocals") ? (Object) (long) names.size() : namesTuple(names);
            }
            case "co_freevars": {
                java.util.ArrayList<String> names = new java.util.ArrayList<>(f.freeNames);
                java.util.Collections.sort(names);
                return namesTuple(names);
            }
            default: return null;
        }
    }

    /** Every attribute of a code object is read-only. */
    static void setCodeAttr(PyCode code, String name) {
        if (name.startsWith("co_")) throw new PyException("AttributeError", "readonly attribute");
        throw new PyException("AttributeError", "'code' object has no attribute '" + name + "' and no __dict__ for setting new attributes");
    }

    /**
     * code.replace(co_flags=...): the one replacement pyJVM supports (types.coroutine marks a generator function with
     * CO_ITERABLE_COROUTINE this way). Every other field would need CPython bytecode and raises the documented error.
     */
    private static Object codeReplace(PyCode code) {
        return new NativeFunction("replace", (args, kwargs) -> replaceCode(code, args, kwargs));
    }

    /** The body of code.replace: always a copy; positional arguments and every keyword but co_flags are refused. */
    static Object replaceCode(PyCode code, java.util.List<Object> args, java.util.Map<Object, Object> kwargs) {
        if (!args.isEmpty()) throw new PyException("TypeError", "replace() takes no positional arguments");
        PyCode out = new PyCode(code.coName, code.coFilename, code.coFirstlineno);
        out.function = code.function;
        out.flagsOverride = code.flagsOverride;
        for (java.util.Map.Entry<Object, Object> e : kwargs.entrySet()) {
            if (!"co_flags".equals(e.getKey()))
                throw new PyException("NotImplementedError", "code.replace(): only co_flags is supported, not '" + e.getKey() + "'");
            Object value = e.getValue();
            if (!PyRuntime.isIntLike(value)) throw new PyException("TypeError", "'" + PyRuntime.typeName(value) + "' object cannot be interpreted as an integer");
            java.math.BigInteger big = PyRuntime.bigInt(value);
            if (big.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
            if (big.signum() < 0) throw new PyException("ValueError", "co_flags must be a positive integer");
            out.flagsOverride = big.longValue();
        }
        return out;
    }

    static Object codeAttr(PyCode code, String name) {
        if (code.flagsOverride != null && name.equals("co_flags")) return code.flagsOverride;
        if (code.function != null) {
            Object own = functionCodeAttr(code.function, name);
            if (own != null) return own;
        }
        if (name.equals("replace") || name.equals("__replace__")) return codeReplace(code);
        if (CodeTypeNames.isMember(name)) {   // names dir(code) lists (C1 ticket 13b): methods answer a callable; bytecode data is an AttributeError (hasattr False, getmembers skips it)
            if (CodeTypeNames.isMethod(name)) return new NativeFunction(name, (args, kwargs) -> codeNamedMethod(code, name, args));
            if (CodeTypeNames.isBytecodeData(name)) throw new PyException("AttributeError", NO_BYTECODE);
        }
        return switch (name) {
            case "co_name", "co_qualname" -> code.coName;
            case "co_filename" -> code.coFilename;
            case "co_firstlineno" -> code.coFirstlineno;
            case "co_flags", "co_argcount", "co_posonlyargcount", "co_kwonlyargcount", "co_nlocals", "co_stacksize" -> 0L;
            case "co_freevars", "co_cellvars", "co_varnames", "co_names", "co_consts" -> new PyTuple();
            case "co_code" -> throw noBytecode();
            default -> throw new PyException("AttributeError", "code has no attribute '" + name + "'");
        };
    }

    /** code.co_lines(), co_positions(), co_branches() read as attributes and then called: co_positions of a traceback code works, the rest need bytecode. */
    private static Object codeNamedMethod(PyCode code, String name, java.util.List<Object> args) {
        if (name.equals("co_positions") && args.isEmpty() && code.shown != null) return TracebackFormat.codePositions(code.shown);
        throw noBytecode();
    }

    /** The one documented error for everything that needs CPython bytecode: dis of functions and code objects. */
    static PyException noBytecode() {
        return new PyException("NotImplementedError", NO_BYTECODE);
    }

    private static final String NO_BYTECODE =
        "pyJVM compiles Python to JVM bytecode and has no CPython bytecode: dis.dis(), dis.get_instructions(), dis.Bytecode and code_info() of functions and code objects are unsupported";

    /** types.CodeType.replace(code, **kw) and CodeType.__replace__(code, **kw) (copy.replace calls the latter on the type); MISSING for the rest. */
    static Object codeTypeKeywordCall(String name, java.util.List<Object> args, java.util.Map<Object, Object> kwargs) {
        if ((name.equals("replace") || name.equals("__replace__")) && !args.isEmpty() && args.get(0) instanceof PyCode code)
            return replaceCode(code, args.subList(1, args.size()), kwargs);
        return PyRuntime.MISSING;
    }

    /** A method call on a code object: the bytecode-dependent ones (co_lines, co_positions, replace...) are unsupported. */
    static PyException codeMethod(String name) {
        if (name.startsWith("co_") || name.equals("replace") || name.startsWith("_varname")) return noBytecode();
        return new PyException("AttributeError", "'code' object has no attribute '" + name + "'");
    }
}
