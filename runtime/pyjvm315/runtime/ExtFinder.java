// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.net.URI;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * The extension-module finder on {@code sys.meta_path} (D2, the dynamic route): after importlib's BuiltinImporter and
 * FrozenImporter, before PathFinder. It answers for a top-level name whose descriptor {@link ExtDescriptor#find} finds;
 * the loader's {@code create_module} goes through {@link ExtModule#load}, as the static route does, so the module object
 * is one per library file. A miss is remembered per (name, {@code PYJVM_EXT_PATH}), so a pure-Python import pays one
 * class-path search per name; {@code invalidate_caches()} forgets the misses.
 */
final class ExtFinder {
    private ExtFinder() {}

    private static final ConcurrentHashMap<String,Boolean> MISSES = new ConcurrentHashMap<>();
    /** Test hook: how often {@link ExtDescriptor#find} ran for each name. */
    static final ConcurrentHashMap<String,AtomicInteger> FIND_CALLS = new ConcurrentHashMap<>();
    private static PyInstance finder;

    /** The descriptor's URL, or null; misses are memoised. */
    static URL lookup(String name) {
        String ext = System.getenv("PYJVM_EXT_PATH");
        String key = name + "\u0000" + (ext == null ? "\u0000" : ext);
        if (MISSES.containsKey(key)) return null;
        FIND_CALLS.computeIfAbsent(name, n -> new AtomicInteger()).incrementAndGet();
        URL url = ExtDescriptor.find(name);
        if (url == null) MISSES.put(key, Boolean.TRUE);
        return url;
    }

    public static Object findSpec(Object self, Object fullname, Object path, Object target) {
        if (path != null || !(fullname instanceof String name) || name.indexOf('.') >= 0 || !ExtDescriptor.validName(name)) return null;
        URL url = lookup(name);
        if (url == null) return null;
        Object specType = PyRuntime.moduleGetattr(ImportSupport.MODULES.get("_frozen_importlib"), "ModuleSpec");
        LinkedHashMap<Object,Object> kw = new LinkedHashMap<>();
        kw.put("origin", url.toString());
        return PyRuntime.callFunction(specType, new ArrayList<Object>(List.of(name, self)), kw);
    }

    public static Object createModule(Object self, Object spec) {
        String name = (String) PyRuntime.getattr(spec, "name");
        Object origin = PyRuntime.getattr(spec, "origin");
        URL url;
        try { url = URI.create((String) origin).toURL(); }
        catch (Exception e) { throw new PyException("ImportError", "extension module '" + name + "': bad origin " + origin); }
        return ExtModule.load(name, url);
    }

    public static Object execModule(Object self, Object module) { return null; }

    public static Object invalidateCaches(Object self) { MISSES.clear(); return null; }

    public static Object repr(Object self) { return "<pyjvm extension module finder>"; }

    /** Puts the finder before importlib's PathFinder (at the end when there is none). Called once importlib is installed. */
    @SuppressWarnings("unchecked")
    static synchronized void install(PyModule sys) {
        if (finder == null) {
            PyClass cls = NativeTypes.define("pyjvm", "ExtensionFinder", null);
            PyDict defaults = new PyDict();
            defaults.put("target", null);
            NativeTypes.method(cls, ExtFinder.class, "find_spec", "findSpec", "self,fullname,path,target", defaults);
            NativeTypes.method(cls, ExtFinder.class, "create_module", "createModule", "self,spec");
            NativeTypes.method(cls, ExtFinder.class, "exec_module", "execModule", "self,module");
            NativeTypes.method(cls, ExtFinder.class, "invalidate_caches", "invalidateCaches", "self");
            NativeTypes.method(cls, ExtFinder.class, "__repr__", "repr", "self");
            NativeTypes.finish(cls);
            finder = new PyInstance(cls);
        }
        if (!(sys.attrs.get("meta_path") instanceof List<?> l)) return;
        List<Object> meta = (List<Object>) l;
        if (meta.contains(finder)) return;
        Object external = ImportSupport.MODULES.get("_frozen_importlib_external");
        Object pathFinder = external == null ? null : PyRuntime.moduleGetattr(external, "PathFinder");
        int at = pathFinder == null ? -1 : meta.indexOf(pathFinder);
        meta.add(at < 0 ? meta.size() : at, finder);
    }
}
