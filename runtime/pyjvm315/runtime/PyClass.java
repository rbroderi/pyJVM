// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.math.BigInteger;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.util.HashMap;
import java.nio.charset.Charset;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Locale;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Set;

final class PyClass {
    final String moduleName;
    /** The module shown in error messages: a declared __module__ wins over the defining module (as in toString). */
    String displayModule() { return attrs.get("__module__") instanceof String declared ? declared : moduleName; }
    /** {@code __name__}: display only (messages, reprs, typeName); writable (C1 ticket 19). Never a key: see {@link #excKey}. */
    String name;
    /**
     * The name the class was created with; never changes. Every use of the class name as a key reads this, not {@link #name}:
     * the exception tables (registerExceptionParent, EXTRA_EXCEPTION_PARENTS, BUILTIN_EXCEPTION_NAMES, PyException.typeName of
     * a raised instance) and the runtime's own lookups of its native classes by name (_thread.lock, the ast node classes,
     * copyreg's bases, weakref's "object"). So renaming a class never changes what an except clause catches (C1 ticket 19).
     */
    final String excKey;
    String qualname;
    final ArrayList<PyClass> bases = new ArrayList<>();
    final LinkedHashMap<String,PyMethod> methods = new SyncMap<>();
    final LinkedHashMap<String,PyProperty> properties = new SyncMap<>();
    final LinkedHashMap<String,Object> attrs = new SyncMap<>();
    List<PyClass> mro = List.of(this);
    PyClass metaclass = null;
    String builtinBaseName = null;
    /** Position of the builtin base among the declared bases (for __bases__ ordering). */
    int builtinBasePos = -1;
    /** Builtin value type this class derives from (int, str, list, dict, ...; see NativeSubclass), resolved at finalization, else null. */
    String nativeKind = null;
    /** Name of the built-in exception type this class ultimately derives from (user-defined exception classes), else null. */
    String exceptionBase = null;
    /** Built-in exception bases declared directly on this class (kept per class: the global name tables clash across modules). */
    /** The bases as written when some of them were rewritten by __mro_entries__ (becomes __orig_bases__). */
    PyTuple origBases;
    final ArrayList<String> ownExcBases = new ArrayList<>(1);
    final LinkedHashSet<String> ownSlots = new LinkedHashSet<>();
    boolean slotsDeclared = false;
    boolean instanceDictAllowed = true;
    boolean finalized = false;
    /** CPython static-type flags for native types (see NativeTypes.seal): immutable (no class attribute set/delete), not subclassable, instances have no __dict__. */
    boolean sealed = false;
    /**
     * Q2 G2-8: CPython's tp_name ({@code mmap.mmap}) for a subclassable native type, shown in the missing-attribute texts of
     * its instances and of the type; null (the default) keeps {@link #name}. Not inherited: a subclass is a heap type.
     */
    String tpName;
    String tpName() { return tpName != null ? tpName : name; }
    /** A sealed native type whose class attributes can still be set and deleted (CPython 3.13/3.14 _curses_panel.panel: heap type without IMMUTABLETYPE); subclassing stays refused. */
    boolean mutableType = false;
    /** C1 ticket 15: CPython's "immutable type" without the other static-type traits: class attributes cannot be set or deleted, but the class can be subclassed and instances are unaffected. Not inherited. */
    boolean immutable = false;
    /** 0 unknown, 1 no, 2 yes: instances keep a separate __dict__ per thread (derives from _thread._local). */
    private byte localKind;
    boolean threadLocalKind() {
        byte k = localKind;
        if (k == 0) {
            k = 1;
            for (PyClass c : mro) if (c == ThreadModule.localClass()) { k = 2; break; }
            if (finalized) localKind = k;
        }
        return k == 2;
    }
    /** A __del__ is visible through the MRO (set at finalization and when __del__ is assigned): instances are allocated as GcFinalizable. */
    boolean hasDel = false;
    /** Instances accept weak references (no __slots__ without __weakref__, not an int/tuple/bytes subclass). */
    boolean weakrefOk = false;
    /** Instances are weakref.proxy objects: attribute access and isinstance forward to the referent. */
    boolean weakProxy = false;
    private static final java.util.concurrent.CopyOnWriteArrayList<WeakReference<PyClass>> ALL = new java.util.concurrent.CopyOnWriteArrayList<>();
    PyClass(String moduleName, String name) { this.moduleName=moduleName; this.name = name; this.excKey = name; this.qualname=name; ALL.add(new WeakReference<>(this)); }

    /** type.__subclasses__(): live classes that list {@code parent} among their direct bases, oldest first. */
    static ArrayList<Object> directSubclasses(PyClass parent) {
        ArrayList<Object> out = new ArrayList<>();
        ArrayList<WeakReference<PyClass>> dead = new ArrayList<>();
        for (WeakReference<PyClass> r : ALL) {
            PyClass c = r.get();
            if (c == null) dead.add(r); else if (c != parent && c.finalized && c.bases.contains(parent)) out.add(c);
        }
        if (dead.size() > 256) ALL.removeAll(dead);
        return out;
    }

    PyMethod lookupMethod(String name) { for (PyClass c:mro){PyMethod m=c.methods.get(name);if(m!=null)return m;if(c.attrs.containsKey(name))return null;} return null; }
    // a name in the attrs of a class before the native property's class shadows it, as in CPython's MRO lookup (q2g2 G2-10:
    // the Python @property closed of bz2.BZ2File / gzip.GzipFile over _io._IOBase.closed)
    PyProperty lookupProperty(String name) { for (PyClass c:mro){PyProperty p=c.properties.get(name);if(p!=null)return p;if(c.attrs.containsKey(name))return null;} return null; }
    Object lookupAttr(String name) { for (PyClass c:mro) if(c.attrs.containsKey(name)) return c.attrs.get(name); return MISSING; }
    int mroIndex(PyClass current){int i=mro.indexOf(current);if(i<0)throw new PyException("TypeError","super(type, obj): type is not in MRO");return i;}
    PyMethod lookupMethodAfter(PyClass current,String name){for(int i=mroIndex(current)+1;i<mro.size();i++){PyClass cls=mro.get(i);PyMethod m=cls.methods.get(name);if(m!=null)return m;if(cls.attrs.containsKey(name))return null;}return null;}
    PyProperty lookupPropertyAfter(PyClass current,String name){for(int i=mroIndex(current)+1;i<mro.size();i++){PyProperty p=mro.get(i).properties.get(name);if(p!=null)return p;}return null;}
    Object lookupAttrAfter(PyClass current,String name){for(int i=mroIndex(current)+1;i<mro.size();i++){PyClass c=mro.get(i);if(c.attrs.containsKey(name))return c.attrs.get(name);}return MISSING;}

    /** Cache of PyRuntime.builtinMroCut for a finalized class: -2 not computed yet; reset whenever mro is recomputed. */
    int builtinCut = -2;

    /** BufferProtocol's cache of "__buffer__ is written in Python": (epoch << 1) | answer; 0 not computed yet (C1 ticket 9). */
    int bufferKey;

    /** "staticmethod", "classmethod" or "property" when a builtin of that name is in the MRO, else null; set when the class is finalized (C1 ticket 12). */
    String descriptorKind = null;
    /** The class derives from {@code type} (a metaclass); set when the class is finalized (C1 ticket 12). */
    boolean metaKind = false;
    /** object.__init_subclass__ bound to this class, built on first access so it compares equal to itself (C1 ticket 11). */
    Object initSubclassFn;

    /**
     * C1 ticket 13: the class's resolved {@code __setattr__}, {@code __delattr__} and {@code __getattribute__} hooks, valid while
     * {@code epoch == HOOK_EPOCH}. Each hook is null (no hook: the name resolves to object's/type's own slot or is absent), a
     * {@link PyMethod} found by {@link #lookupMethod}, {@link #NONE_HOOK} for a stored None, or the attribute value found by
     * {@link #lookupAttr} (any other callable or descriptor). Immutable and published as one reference: replaced, never mutated.
     */
    static final class HookSet {
        final int epoch;
        final Object set, del, getattribute;
        HookSet(int epoch, Object set, Object del, Object getattribute) { this.epoch = epoch; this.set = set; this.del = del; this.getattribute = getattribute; }
    }
    /** A hook name bound to None in a class: calling it raises CPython's "'NoneType' object is not callable". */
    static final Object NONE_HOOK = new Object();
    /** Bumped after one of the three hook names is written to or removed from a finalized class, and after computeMro of a finalized class. */
    static volatile int HOOK_EPOCH = 0;
    /** Never equal to HOOK_EPOCH (hooksChanged skips -1): a class starts stale. */
    private static final HookSet STALE = new HookSet(-1, null, null, null);
    HookSet hooks = STALE;

    static synchronized void hooksChanged() { int e = HOOK_EPOCH + 1; HOOK_EPOCH = e == -1 ? 0 : e; }
    static boolean isHookName(String name) { return name.equals("__setattr__") || name.equals("__delattr__") || name.equals("__getattribute__"); }
    /** Call after {@code name} was written to or removed from {@code cls.attrs}/{@code cls.methods}; creating a class (not finalized yet) does not bump. */
    static void hookWritten(PyClass cls, String name) { if (cls.finalized && isHookName(name)) hooksChanged(); }

    /** The {@code __setattr__} hook (see {@link HookSet}) or null; without a hook: a field read, a volatile read and a compare. */
    Object setattrHook() { HookSet h = hooks; return h.epoch == HOOK_EPOCH ? h.set : rebuildHooks().set; }
    Object delattrHook() { HookSet h = hooks; return h.epoch == HOOK_EPOCH ? h.del : rebuildHooks().del; }
    Object getattributeHook() { HookSet h = hooks; return h.epoch == HOOK_EPOCH ? h.getattribute : rebuildHooks().getattribute; }

    private HookSet rebuildHooks() {
        int e = HOOK_EPOCH;   // read before the lookups: a change made during them leaves this set stale
        HookSet h = new HookSet(e, findHook("__setattr__"), findHook("__delattr__"), findHook("__getattribute__"));
        if (finalized) hooks = h;
        return h;
    }

    private Object findHook(String name) {
        PyMethod m = lookupMethod(name);
        if (m != null) return m;
        Object a = lookupAttr(name);
        if (a == MISSING) return null;
        if (a == null) return NONE_HOOK;
        if (a instanceof BuiltinBoundMethod bm && bm.name.equals(name) && bm.self instanceof PyBuiltinType bt
            && (bt.name.equals("object") || bt.name.equals("type"))) return null;   // object.__setattr__ stored in a class: the raw path
        return a;
    }

    /** Every declared base in written order (PyClass or PyBuiltinType), as classAddBase accepted it: __bases__ of an exception class. */
    final ArrayList<Object> declBases = new ArrayList<>(2);
    /**
     * CPython's C3 order over PyClass and PyBuiltinType elements, for a class with {@code exceptionBase != null} only (else null):
     * __mro__, mro(), typeMro (issubclass, super()). {@link #mro} is its projection onto the PyClass elements.
     */
    List<Object> fullMro = null;
    static final byte EXC_STR_BASE = 0, EXC_STR_KEY = 1, EXC_STR_OS = 2;
    /** Whose __str__ str() of an instance uses: the first builtin in fullMro with its own __str__ (KeyError's, OSError's, else BaseException's). */
    byte excStr = EXC_STR_BASE;
    /** The first OSError-family builtin in fullMro (CPython lays the instance out as an OSError, wherever it stands), else null. */
    String excOsBase = null;
    /** The builtin __init__ that fullMro resolves to on this lane is OSError's, so OSError.__new__ parses errno/strerror/filename. */
    boolean excOsParse = false;
    /** exceptionBase (the primary builtin exception base) is OSError or one of its subclasses. */
    boolean excOsPrimary = false;
    /** Whether builtin exception {@code name} has __init__ in its own __dict__ on this lane (super() stops there). */
    static boolean excOwnsInit(String name) { return !LangVersion.atLeast(3, 14) || OWN_INIT_314.contains(name); }
    /** Builtin exceptions with __init__ in their own __dict__ on 3.14+ (3.13: every builtin exception has one). */
    private static final Set<String> OWN_INIT_314 = Set.of("AttributeError", "BaseException", "BaseExceptionGroup", "ImportError", "NameError",
        "OSError", "StopIteration", "SyntaxError", "SystemExit", "UnicodeDecodeError", "UnicodeEncodeError", "UnicodeTranslateError");
    /** Builtin exceptions with __str__ in their own __dict__ that keep BaseException's text for pyStr (3.13 adds AttributeError, NameError). */
    private static final Set<String> OWN_STR_BASE = Set.of("BaseException", "BaseExceptionGroup", "ImportError", "SyntaxError",
        "UnicodeDecodeError", "UnicodeEncodeError", "UnicodeTranslateError");

    void computeMro() {
        try {
            computeMro0();
        } finally {
            BufferProtocol.classChanged();   // after the new mro is in place: subclasses may resolve __buffer__ differently (C1 ticket 9)
            if (finalized) hooksChanged();   // likewise the attribute hooks (C1 ticket 13); a new class has no cached hooks yet
        }
    }

    private void computeMro0() {
        builtinCut = -2;
        if (exceptionBase != null) { computeExceptionMro(); return; }
        fullMro = null;
        if (bases.isEmpty()) { mro = List.of(this); return; }
        ArrayList<List<Object>> seqs = new ArrayList<>();
        for (PyClass base : bases) seqs.add(new ArrayList<>(base.mro));
        seqs.add(new ArrayList<>(bases));
        ArrayList<PyClass> out = new ArrayList<>();
        for (Object o : c3Merge(this, seqs)) out.add((PyClass) o);
        mro = List.copyOf(out);
    }

    /** Design items 2-3 of C1 ticket 5: the C3 merge over builtin exception bases too; mro keeps the PyClass elements in that order. */
    private void computeExceptionMro() {
        ArrayList<List<Object>> seqs = new ArrayList<>();
        for (Object base : declBases) seqs.add(new ArrayList<>(typeMro(base)));
        seqs.add(new ArrayList<>(declBases));
        List<Object> full = List.copyOf(c3Merge(this, seqs));
        ArrayList<PyClass> out = new ArrayList<>();
        for (Object o : full) if (o instanceof PyClass c) out.add(c);
        boolean lane314 = LangVersion.atLeast(3, 14);
        byte str = EXC_STR_BASE; boolean strFound = false;
        String osBase = null, initOwner = null;
        for (Object o : full) {
            if (!(o instanceof PyBuiltinType b) || !exceptionIsSubclass(b.name, "BaseException")) continue;
            if (!strFound) {
                if (b.name.equals("KeyError")) { str = EXC_STR_KEY; strFound = true; }
                else if (b.name.equals("OSError")) { str = EXC_STR_OS; strFound = true; }
                else if (OWN_STR_BASE.contains(b.name) || !lane314 && (b.name.equals("AttributeError") || b.name.equals("NameError"))) strFound = true;
            }
            if (osBase == null && exceptionIsSubclass(b.name, "OSError")) osBase = b.name;
            if (initOwner == null && excOwnsInit(b.name)) initOwner = b.name;
        }
        fullMro = full;
        mro = List.copyOf(out);
        excStr = str;
        excOsBase = osBase;
        excOsParse = initOwner != null && exceptionIsSubclass(initOwner, "OSError");
        excOsPrimary = exceptionIsSubclass(exceptionBase, "OSError");
    }

    /** C3 linearization of {@code head} over {@code seqs} (consumed); CPython's TypeError, naming the blocked heads, when it cannot finish. */
    private static ArrayList<Object> c3Merge(PyClass head, ArrayList<List<Object>> seqs) {
        ArrayList<Object> out = new ArrayList<>();
        out.add(head);
        while (true) {
            seqs.removeIf(List::isEmpty);
            if (seqs.isEmpty()) return out;
            Object candidate = null;
            for (List<Object> seq : seqs) {
                Object first = seq.get(0);
                boolean inTail = false;
                for (List<Object> other : seqs) {
                    if (other.size() > 1 && other.subList(1, other.size()).contains(first)) { inTail = true; break; }
                }
                if (!inTail) { candidate = first; break; }
            }
            if (candidate == null) {
                LinkedHashSet<String> heads = new LinkedHashSet<>();
                for (List<Object> seq : seqs) heads.add(seq.get(0) instanceof PyClass c ? c.name : ((PyBuiltinType) seq.get(0)).name);
                throw new PyException("TypeError", "Cannot create a consistent method resolution order (MRO) for bases " + String.join(", ", heads));
            }
            out.add(candidate);
            for (List<Object> seq : seqs) if (!seq.isEmpty() && seq.get(0) == candidate) seq.remove(0);
        }
    }
    /** CPython's type_repr: {@code <class 'module.QualName'>}; {@code <class 'Name'>} (tp_name) in builtins (C1 ticket 19: qualname). */
    @Override public String toString() { String m = attrs.get("__module__") instanceof String declared ? declared : moduleName; return "<class '" + (m.equals("builtins") ? name : m + "." + qualname) + "'>"; }
}
