// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.lang.foreign.Arena;
import java.lang.foreign.SymbolLookup;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.nio.charset.Charset;
import java.nio.file.FileSystemNotFoundException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Locale;

/**
 * Finds and opens the native libraries that ship with the runtime (R2-01).
 *
 * <p>Leaf class: JDK imports only, no dependency on the Python runtime, so it compiles and runs alone (the probe in
 * {@code tests/native} relies on that). System properties and the environment are read at call time. Libraries are
 * opened in {@link Arena#global()} and never unloaded.
 *
 * <p>A library lives at {@code <dir>/<platform>/<fileName>} relative to an anchor class. When that resource is a
 * regular file it is used in place. Any other resource (inside a jar) goes through the extraction cache,
 * {@link NativeLibCache}, which returns a copy only after verifying its full SHA-256.
 */
final class NativeLoader {
    private NativeLoader() {}

    /** A complete, user-facing message; callers wrap it in their own error type. */
    static final class Failure extends RuntimeException {
        private static final long serialVersionUID = 1L;

        Failure(String message) {
            super(message);
        }
    }

    private static final String TAGS = "linux-x86_64, linux-aarch64, macos-aarch64, windows-x86_64";
    /** Shared with {@link NativeLibCache} for its messages. */
    static final String CODE_PAGE_TAIL = "characters outside the system code page";

    /** First resolution per resource URL; a failure is never stored. */
    private static final HashMap<String, Path> RESOLVED = new HashMap<>();

    /** {@code windows-x86_64}, {@code linux-x86_64}, {@code linux-aarch64} or {@code macos-aarch64}. */
    static String platform() {
        String os = System.getProperty("os.name", "");
        String arch = System.getProperty("os.arch", "").toLowerCase(Locale.ROOT);
        String cpu = arch.equals("amd64") || arch.equals("x86_64") ? "x86_64"
                : arch.equals("aarch64") || arch.equals("arm64") ? "aarch64" : null;
        String tag = null;
        if (cpu != null) {
            if (os.startsWith("Windows") && cpu.equals("x86_64")) tag = "windows-x86_64";
            else if (os.startsWith("Linux")) tag = "linux-" + cpu;
            else if (os.startsWith("Mac OS X") && cpu.equals("aarch64")) tag = "macos-aarch64";
        }
        if (tag == null) {
            throw new Failure("unsupported host " + os + "/" + System.getProperty("os.arch", "")
                    + ": pyJVM native libraries exist for " + TAGS);
        }
        return tag;
    }

    /** {@code <stem>.dll}, {@code lib<stem>.so} or {@code lib<stem>.dylib}. */
    static String fileName(String stem) {
        String tag = platform();
        if (tag.startsWith("windows")) return stem + ".dll";
        if (tag.startsWith("macos")) return "lib" + stem + ".dylib";
        return "lib" + stem + ".so";
    }

    private static String relative(String dir, String stem) {
        return dir + "/" + platform() + "/" + fileName(stem);
    }

    /**
     * The library file for {@code anchor}'s resource {@code <dir>/<platform>/<fileName(stem)>}: {@code null} when the
     * resource is absent (or is a {@code file:} URL that is not a regular file); the path itself when the resource is
     * a regular file; for any other URL (inside a jar) the verified copy in the extraction cache; a {@link Failure}
     * for anything else.
     */
    static Path locate(Class<?> anchor, String dir, String stem) {
        URL url = anchor.getResource(relative(dir, stem));
        if (url == null) return null;
        return locateUrl(url, fileName(stem));
    }

    /**
     * The library file for the resource {@code url} (R2-02: an extension's library, found beside its descriptor), by
     * {@link #locate}'s rules; {@code fileName} names the copy in the extraction cache.
     */
    static Path locateUrl(URL url, String fileName) {
        String key = url.toString();
        synchronized (NativeLoader.class) {
            Path known = RESOLVED.get(key);
            if (known != null) return known;
            if (!"file".equals(url.getProtocol())) {
                Path cached = NativeLibCache.extract(url, fileName);
                RESOLVED.put(key, cached);
                return cached;
            }
            Path path = filePath(url);
            if (!Files.isRegularFile(path)) return null;
            String bad = unloadable(path);
            if (bad != null) throw codePage(path, bad);
            RESOLVED.put(key, path);
            trace(path, "in-place");
            return path;
        }
    }

    /**
     * Where {@link #locate} looked, for messages: beside the anchor's class file when that is a file, else the
     * resource name.
     */
    static String expected(Class<?> anchor, String dir, String stem) {
        String rel = relative(dir, stem);
        if (dir.startsWith("/")) return rel.substring(1);
        String simple = anchor.getName().substring(anchor.getName().lastIndexOf('.') + 1);
        URL self = anchor.getResource(simple + ".class");
        if (self != null && "file".equals(self.getProtocol())) {
            try {
                return filePath(self).resolveSibling(rel).toString();
            } catch (Failure e) {
                // not a usable file URL: fall through to the resource name, which is only used in messages
            }
        }
        String pkg = anchor.getPackageName().replace('.', '/');
        return pkg.isEmpty() ? rel : pkg + "/" + rel;
    }

    /** Opens the library for the life of the process. */
    static SymbolLookup open(Path file) {
        String bad = unloadable(file);
        if (bad != null) throw codePage(file, bad);
        try {
            return SymbolLookup.libraryLookup(file.toAbsolutePath(), Arena.global());
        } catch (IllegalArgumentException e) {
            throw new Failure("cannot load " + file + " (" + e.getMessage() + ")");
        } catch (IllegalCallerException e) {
            throw new Failure("native access is disabled for pyJVM: run java with --enable-native-access=ALL-UNNAMED, "
                    + "or put 'Enable-Native-Access: ALL-UNNAMED' in the manifest of the application jar");
        }
    }

    private static Path filePath(URL url) {
        try {
            URI uri = url.toURI();
            return Path.of(uri);
        } catch (URISyntaxException | IllegalArgumentException | FileSystemNotFoundException e) {
            throw new Failure("cannot use " + url + " as a file (" + e.getMessage()
                    + "); move the pyJVM runtime to a path without special characters or rebuild it");
        }
    }

    private static Failure codePage(Path file, String charset) {
        return new Failure("cannot load " + file + ": on Windows the JDK cannot open a library whose path has "
                + CODE_PAGE_TAIL + " (" + charset + "); move it to a path without such characters");
    }

    /**
     * Windows only: the name of the system code page when {@code p} has characters outside it (the JDK cannot open
     * such a path, spike S6); {@code null} otherwise, and also when the code page cannot be determined. Package-private
     * only for {@link NativeLibCache}'s cache-root rule (amendment A1).
     */
    static String unloadable(Path p) {
        if (!System.getProperty("os.name", "").startsWith("Windows")) return null;
        Charset cs = charset(System.getProperty("sun.jnu.encoding"));
        if (cs == null) cs = charset(System.getProperty("native.encoding"));
        if (cs == null) return null;
        return cs.newEncoder().canEncode(p.toAbsolutePath().toString()) ? null : cs.name();
    }

    private static Charset charset(String name) {
        if (name == null || name.isEmpty()) return null;
        try {
            return Charset.forName(name);
        } catch (IllegalArgumentException e) {   // unknown or illegal name: the caller tries the next property
            return null;
        }
    }

    /** {@code PYJVM_NATIVE_TRACE=1}: a first resolution, {@code in-place}, {@code extracted} or {@code cached}. */
    static void trace(Path path, String how) {
        traceLine("pyjvm: native library " + path + " " + how);
    }

    /** {@code PYJVM_NATIVE_TRACE=1}: one line on stderr. */
    static void traceLine(String line) {
        if ("1".equals(System.getenv("PYJVM_NATIVE_TRACE"))) {
            System.err.println(line);
            System.err.flush();
        }
    }
}
