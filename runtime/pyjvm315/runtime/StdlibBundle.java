// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.DataFormatException;
import java.util.zip.Inflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * The precompiled standard library that ships inside the runtime build (N6 ctypes ticket 10c): {@code build_runtime}
 * compiles every importable module of the building interpreter's {@code Lib} and importlib's two frozen modules into
 * {@code pyjvm315/runtime/stdlib/stdlib<major><minor>.jar}, beside the runtime classes. {@link ClassCache#lookup} asks
 * here first, so a module imported from {@code PYJVM_STDLIB} (and the frozen bootstrap) is not compiled in the process.
 *
 * <p>The archive is used only when it sits in the same class path element as the runtime classes, was made for the
 * running language version, and carries the build key of that runtime build ({@code pyjvm315/runtime/build.key}, written
 * by the same {@code build_runtime}); otherwise it is ignored with a message on stderr. Each entry is in the
 * {@link ClassCache} entry format, so it is used only for exactly the source text it was compiled from: a different
 * {@code Lib} (another patch release, an edited file) just compiles as before. Entries of {@code Lib} files were compiled
 * under the file name {@link #PLACEHOLDER}{@code <relative path>}; that one constant is replaced by the importing file's
 * real path, which makes the class bytes identical to what compiling that file in the process produces.
 */
final class StdlibBundle {
    private StdlibBundle() {}

    /** The file name the build compiles {@code Lib/<rel>} under; must equal {@code pyjvm315.stdlib_bundle.PLACEHOLDER}. */
    static final String PLACEHOLDER = "\u0001pyjvm-stdlib\u0001/";
    static final String MANIFEST = "META-INF/pyjvm-stdlib.txt";

    private interface Archive { byte[] read(String name) throws IOException; }

    private static volatile boolean opened;
    private static Archive archive;
    private static Path stdlibRoot;

    /** Shipped class bytes for this exact source and file name (mode exec, optimize 0, current grammar), or null. */
    static byte[] lookup(String filename, String source) {
        String key = key(filename);
        if (key == null) return null;
        Archive a = archive();
        if (a == null) return null;
        byte[] raw;
        try { raw = a.read(key + ".cls"); } catch (IOException e) { ClassCache.note("bundled-unreadable " + filename + ": " + e); return null; }
        if (raw == null) return null;                     // a module the build could not compile, or not part of the library
        byte[] cls = ClassCache.parseEntry(raw, source);
        if (cls != null && key.startsWith("lib/")) cls = renameConstant(cls, PLACEHOLDER + key.substring(4), filename);
        if (cls == null) { ClassCache.note("bundled-stale " + filename); return null; }
        ClassCache.note("bundled " + filename);
        return cls;
    }

    /** {@code frozen/<name>} for {@code <frozen name>}, {@code lib/<path relative to PYJVM_STDLIB>} for a library file, else null. */
    private static String key(String filename) {
        if (filename.startsWith("<frozen ") && filename.endsWith(">")) return "frozen/" + filename.substring(8, filename.length() - 1);
        if (filename.startsWith("<") || !filename.endsWith(".py")) return null;
        Path root = stdlibRoot();
        if (root == null) return null;
        try {
            Path p = Path.of(filename).toAbsolutePath().normalize();
            if (!p.startsWith(root)) return null;
            String rel = root.relativize(p).toString().replace('\\', '/');
            return rel.isEmpty() || rel.startsWith("..") ? null : "lib/" + rel;
        } catch (RuntimeException e) { return null; }
    }

    private static synchronized Path stdlibRoot() {
        if (stdlibRoot == null) {
            String dir = ImportSupport.stdlibDir();
            if (dir == null) return null;
            try { stdlibRoot = Path.of(dir).toAbsolutePath().normalize(); } catch (RuntimeException e) { return null; }
        }
        return stdlibRoot;
    }

    private static Archive archive() {
        if (!opened) {
            synchronized (StdlibBundle.class) {
                if (!opened) { archive = open(); opened = true; }
            }
        }
        return archive;
    }

    private static Archive open() {
        String jarName = "pyjvm315/runtime/stdlib/stdlib" + LangVersion.MAJOR + LangVersion.MINOR + ".jar", keyName = "pyjvm315/runtime/build.key";
        Path where;
        try {
            java.security.CodeSource cs = StdlibBundle.class.getProtectionDomain().getCodeSource();
            if (cs == null || cs.getLocation() == null) { ClassCache.note("no bundled stdlib: the runtime's location is unknown"); return null; }
            where = Path.of(cs.getLocation().toURI());
        } catch (Exception e) { ClassCache.note("no bundled stdlib: " + e); return null; }
        String shown = where + "!" + jarName;
        byte[] buildKey;
        Archive a;
        try {
            if (Files.isDirectory(where)) {
                Path jar = where.resolve(jarName);
                if (!Files.isRegularFile(jar)) { ClassCache.note("no bundled stdlib at " + jar); return null; }
                Path keyFile = where.resolve(keyName);
                buildKey = Files.isRegularFile(keyFile) ? Files.readAllBytes(keyFile) : null;
                ZipFile z = new ZipFile(jar.toFile());
                a = name -> {
                    ZipEntry e = z.getEntry(name);
                    if (e == null) return null;
                    try (InputStream in = z.getInputStream(e)) { return in.readAllBytes(); }
                };
                shown = jar.toString();
            } else {
                // the runtime packed into one jar: the archive is an entry of it, read into memory once
                try (ZipFile outer = new ZipFile(where.toFile())) {
                    ZipEntry inner = outer.getEntry(jarName);
                    if (inner == null) { ClassCache.note("no bundled stdlib in " + where); return null; }
                    ZipEntry k = outer.getEntry(keyName);
                    try (InputStream in = k == null ? null : outer.getInputStream(k)) { buildKey = in == null ? null : in.readAllBytes(); }
                    byte[] data;
                    try (InputStream in = outer.getInputStream(inner)) { data = in.readAllBytes(); }
                    a = memoryZip(data);
                }
            }
            String why = check(a, buildKey);
            if (why != null) {
                System.err.println("pyjvm: ignoring the bundled standard library " + shown + ": " + why);
                return null;
            }
        } catch (IOException | RuntimeException e) {
            System.err.println("pyjvm: ignoring the bundled standard library " + shown + ": " + e);
            return null;
        }
        ClassCache.note("bundled stdlib " + shown);
        return a;
    }

    /** Null when the archive belongs to this runtime build and language version, else the reason. */
    private static String check(Archive a, byte[] buildKey) throws IOException {
        byte[] manifest = a.read(MANIFEST);
        if (manifest == null) return "it has no " + MANIFEST;
        String format = null, lang = null, build = null;
        for (String line : new String(manifest, StandardCharsets.UTF_8).split("\n")) {
            String[] f = line.split("\t");
            if (f.length < 2) continue;
            switch (f[0]) {
                case "pyjvm-stdlib" -> format = f[1];
                case "lang" -> lang = f[1];
                case "build" -> build = f[1];
                default -> { }
            }
        }
        if (!"1".equals(format)) return "unsupported format " + format;
        String running = LangVersion.MAJOR + "." + LangVersion.MINOR;
        if (!running.equals(lang)) return "it was built for Python " + lang + ", this is " + running;
        String own = buildKey == null ? null : new String(buildKey, StandardCharsets.UTF_8).trim();
        if (own == null) return "the runtime has no build key";
        if (!own.equals(build)) return "it belongs to another runtime build (" + build + ", this is " + own + ")";
        return null;
    }

    // ---- an archive held in memory (a jar inside the runtime jar) ------------------------------------------------

    private static Archive memoryZip(byte[] data) throws IOException {
        ByteBuffer b = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN);
        int eocd = -1;
        for (int i = data.length - 22; i >= Math.max(0, data.length - 22 - 65535); i--)
            if (b.getInt(i) == 0x06054b50) { eocd = i; break; }
        if (eocd < 0) throw new IOException("not a zip archive");
        int count = b.getShort(eocd + 10) & 0xffff;
        int at = b.getInt(eocd + 16);
        Map<String, long[]> entries = new HashMap<>();
        for (int n = 0; n < count; n++) {
            if (at < 0 || at + 46 > data.length || b.getInt(at) != 0x02014b50) throw new IOException("bad central directory");
            int method = b.getShort(at + 10) & 0xffff, nameLen = b.getShort(at + 28) & 0xffff;
            int extraLen = b.getShort(at + 30) & 0xffff, commentLen = b.getShort(at + 32) & 0xffff;
            long csize = b.getInt(at + 20) & 0xffffffffL, usize = b.getInt(at + 24) & 0xffffffffL, local = b.getInt(at + 42) & 0xffffffffL;
            String name = new String(data, at + 46, nameLen, StandardCharsets.UTF_8);
            entries.put(name, new long[]{method, csize, usize, local});
            at += 46 + nameLen + extraLen + commentLen;
        }
        return name -> {
            long[] e = entries.get(name);
            if (e == null) return null;
            int local = (int) e[3];
            if (local + 30 > data.length || b.getInt(local) != 0x04034b50) throw new IOException("bad local header for " + name);
            int start = local + 30 + (b.getShort(local + 26) & 0xffff) + (b.getShort(local + 28) & 0xffff);
            if (start + e[1] > data.length || e[2] > Integer.MAX_VALUE) throw new IOException("truncated entry " + name);
            if (e[0] == 0) return java.util.Arrays.copyOfRange(data, start, start + (int) e[1]);
            if (e[0] != 8) throw new IOException("unsupported compression method " + e[0] + " for " + name);
            Inflater inf = new Inflater(true);
            try {
                inf.setInput(data, start, (int) e[1]);
                byte[] out = new byte[(int) e[2]];
                int got = 0;
                while (got < out.length) {
                    int r = inf.inflate(out, got, out.length - got);
                    if (r == 0 && (inf.finished() || inf.needsInput() || inf.needsDictionary())) break;
                    got += r;
                }
                if (got != out.length) throw new IOException("short entry " + name);
                return out;
            } catch (DataFormatException ex) {
                throw new IOException("corrupt entry " + name + ": " + ex.getMessage());
            } finally { inf.end(); }
        };
    }

    // ---- the file name constant ----------------------------------------------------------------------------------

    /**
     * Class bytes with the one CONSTANT_Utf8 equal to {@code from} replaced by {@code to}; null when there is none. Other
     * constants refer to it by index, not by offset, so a different length is fine.
     */
    static byte[] renameConstant(byte[] cls, String from, String to) {
        try {
            DataInputStream in = new DataInputStream(new java.io.ByteArrayInputStream(cls));
            if (in.readInt() != 0xCAFEBABE) return null;
            in.readUnsignedShort(); in.readUnsignedShort();
            int n = in.readUnsignedShort();
            int pos = 10, found = -1, foundEnd = -1;
            for (int i = 1; i < n; i++) {
                int t = in.readUnsignedByte();
                int start = pos;
                pos++;
                switch (t) {
                    case 1 -> {
                        int len = in.readUnsignedShort();
                        byte[] utf = new byte[len];
                        in.readFully(utf);
                        pos += 2 + len;
                        if (found < 0 && utf8Equals(utf, from)) { found = start; foundEnd = pos; }
                    }
                    case 3, 4 -> { in.skipNBytes(4); pos += 4; }
                    case 5, 6 -> { in.skipNBytes(8); pos += 8; i++; }
                    case 7, 8, 16, 19, 20 -> { in.skipNBytes(2); pos += 2; }
                    case 9, 10, 11, 12, 17, 18 -> { in.skipNBytes(4); pos += 4; }
                    case 15 -> { in.skipNBytes(3); pos += 3; }
                    default -> { return null; }
                }
            }
            if (found < 0) return null;
            ByteArrayOutputStream out = new ByteArrayOutputStream(cls.length + to.length() * 3);
            out.write(cls, 0, found);
            DataOutputStream d = new DataOutputStream(out);
            d.writeByte(1);
            d.writeUTF(to);                                // modified UTF-8 with its u2 length: the class file Utf8 format
            d.flush();
            out.write(cls, foundEnd, cls.length - foundEnd);
            return out.toByteArray();
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    private static boolean utf8Equals(byte[] utf, String s) {
        if (utf.length < s.length()) return false;
        try {
            ByteArrayOutputStream b = new ByteArrayOutputStream(utf.length + 2);
            new DataOutputStream(b).writeUTF(s);
            byte[] enc = b.toByteArray();
            return enc.length - 2 == utf.length && java.util.Arrays.equals(enc, 2, enc.length, utf, 0, utf.length);
        } catch (IOException e) { return false; }
    }
}
