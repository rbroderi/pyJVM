// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.DirectoryStream;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileAttribute;
import java.nio.file.attribute.FileTime;
import java.nio.file.attribute.PosixFileAttributes;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;

/**
 * The extraction cache of {@link NativeLoader} (R2-01): a library resource that is not a plain file (inside a jar)
 * is copied to {@code <root>/extracted/<first 32 hex digits of its SHA-256>/<fileName>} and loaded from there.
 *
 * <p>Invariant: no cache path is returned unless this process has, immediately before, read the whole file and found
 * its size and SHA-256 equal to the resource's ({@link #verified} is the only exit). On Linux a truncated library is
 * not an exception but a JVM crash. Writes go to a temp file in the entry directory and are renamed into place; a
 * process that loses a race (on Windows the move fails while another process holds the DLL loaded) verifies and uses
 * the winner's file. No lock file. JDK imports only; loaded only when an archive resource is located.
 */
final class NativeLibCache {
    private NativeLibCache() {}

    private static final String CACHE_ENV = "PYJVM_NATIVE_CACHE";
    private static final long DAY_MS = 86_400_000L;
    private static final long ENTRY_MAX_AGE_MS = 30 * DAY_MS;
    private static final int TMP_ATTEMPTS = 8;

    /** Temp-file names; the holder makes the generator on first use, so loading this class touches nothing. */
    private static final class Names {
        static final SecureRandom RANDOM = new SecureRandom();
    }

    /**
     * The cache copy of {@code url}, named {@code name}: reused when it verifies, else written to a temp file in the
     * entry directory and renamed over the entry. Every path returned comes from {@link #verified}.
     */
    static Path extract(URL url, String name) {
        byte[] bytes;
        try (InputStream in = url.openStream()) {
            bytes = in.readAllBytes();
        } catch (IOException e) {
            throw new NativeLoader.Failure("cannot read " + url + " (" + e + ")");
        }
        String sha = HexFormat.of().formatHex(sha256().digest(bytes));
        String h = sha.substring(0, 32);
        Path root = cacheRoot(Path.of("extracted", h, name));
        Path ext = root.resolve("extracted");
        Path entry = ext.resolve(h);
        Path target = entry.resolve(name);
        trustedDir(ext);
        trustedDir(entry);
        Path hit = verified(ext, entry, target, bytes.length, sha);
        if (hit != null) {
            touch(entry);
            NativeLoader.trace(hit, "cached");
            return hit;
        }
        Path tmp = writeTemp(entry, bytes);
        try {
            Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (AtomicMoveNotSupportedException e) {
            throw new NativeLoader.Failure(entry + " does not support atomic rename; set " + CACHE_ENV
                    + " to a local directory");
        } catch (IOException e) {
            // Windows: AccessDeniedException while another process holds the entry loaded (spike S3)
            deleteQuietly(tmp);
            Path won = verified(ext, entry, target, bytes.length, sha);
            if (won == null) {
                throw new NativeLoader.Failure("native cache entry " + target + " is damaged and cannot be replaced ("
                        + e + "); delete it");
            }
            NativeLoader.traceLine("pyjvm: native cache entry " + target + " not replaced (" + e
                    + "); the existing file verified");
            NativeLoader.trace(won, "cached");
            return won;
        } finally {
            deleteQuietly(tmp);   // after a successful move the name no longer exists
        }
        Path mine = verified(ext, entry, target, bytes.length, sha);
        if (mine == null) {
            throw new NativeLoader.Failure("native cache entry " + target + " does not match " + url
                    + " after it was written; delete it");
        }
        NativeLoader.trace(mine, "extracted");
        cleanup(ext, entry);
        return mine;
    }

    /**
     * The only way out of the cache: {@code target} when this process has just read the whole file and found its size
     * and SHA-256 equal to {@code size} and {@code sha}; {@code null} when it is absent, differs, is not a plain file
     * or (POSIX) is not owned by this user or is writable by others. The directory checks run first, every time.
     */
    private static Path verified(Path ext, Path entry, Path target, long size, String sha) {
        trust(ext);
        trust(entry);
        try {
            BasicFileAttributes a = Files.readAttributes(target, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!a.isRegularFile() || a.size() != size || untrusted(target) != null) return null;
            MessageDigest md = sha256();
            long n = 0;
            try (InputStream in = Files.newInputStream(target, LinkOption.NOFOLLOW_LINKS)) {
                byte[] buf = new byte[1 << 16];
                for (int r; (r = in.read(buf)) != -1; ) {
                    md.update(buf, 0, r);
                    n += r;
                }
            }
            return n == size && HexFormat.of().formatHex(md.digest()).equals(sha) ? target : null;
        } catch (IOException e) {
            return null;   // absent or unreadable: not a verified copy (the caller replaces it or fails)
        }
    }

    /**
     * The cache root (plan D3 with amendment A1): {@code PYJVM_NATIVE_CACHE} with no fall-through, else
     * {@code <user.home>/.cache/pyjvm-native}, else {@code <java.io.tmpdir>/pyjvm-native-<user>}. A candidate whose
     * entry path ({@code rel} under it) the JDK could not open on Windows is skipped, as is one that cannot be created
     * or written. Every root must pass the {@link #trust} rules on POSIX (owned by this user, not a link, not group- or
     * world-writable): otherwise another user could rename {@code extracted} away between verification and the load
     * and put a link to their own library in its place. The same holds for every parent of the root, which is not
     * checked here: the parents of the root must not be writable by other users (without the sticky bit).
     */
    private static Path cacheRoot(Path rel) {
        String env = System.getenv(CACHE_ENV);
        if (env != null && !env.isEmpty()) {
            String head = CACHE_ENV + "=" + env + " cannot be used: ";
            Path root;
            try {
                root = Path.of(env).toAbsolutePath();
            } catch (InvalidPathException e) {
                throw new NativeLoader.Failure(head + e.getMessage());
            }
            String bad = NativeLoader.unloadable(root.resolve(rel));
            if (bad != null) {
                throw new NativeLoader.Failure(head + "on Windows the JDK cannot open a library whose path has "
                        + NativeLoader.CODE_PAGE_TAIL + " (" + bad + ")");
            }
            String why = usable(root);
            if (why == null) why = distrust(root);
            if (why != null) throw new NativeLoader.Failure(head + why);
            return root;
        }
        String user = System.getProperty("user.name", "").replaceAll("[^A-Za-z0-9._-]", "_");
        String[][] candidates = {
            {System.getProperty("user.home", ""), ".cache", "pyjvm-native"},
            {System.getProperty("java.io.tmpdir", ""), "pyjvm-native-" + user},
        };
        List<String> tried = new ArrayList<>();
        List<String> reasons = new ArrayList<>();
        String charset = null;
        int codePage = 0;
        for (int i = 0; i < candidates.length; i++) {
            String[] c = candidates[i];
            if (c[0].isEmpty()) continue;
            Path root;
            try {
                root = Path.of(c[0], Arrays.copyOfRange(c, 1, c.length)).toAbsolutePath();
            } catch (InvalidPathException e) {
                tried.add(String.join("/", c));
                reasons.add(String.join("/", c) + " (" + e.getMessage() + ")");
                continue;
            }
            tried.add(root.toString());
            String bad = NativeLoader.unloadable(root.resolve(rel));
            if (bad != null) {
                charset = bad;
                codePage++;
                reasons.add(root + " (" + NativeLoader.CODE_PAGE_TAIL + ", " + bad + ")");
                continue;
            }
            String why = usable(root);
            if (why == null) {
                if (i == 1) {
                    trust(root);   // the last candidate, inside a shared temp directory: refused outright
                    return root;
                }
                why = distrust(root);   // the home candidate: an untrusted root skips to the temp candidate
                if (why == null) return root;
            }
            reasons.add(root + " (" + why + ")");
        }
        if (codePage > 0 && codePage == tried.size()) {
            throw new NativeLoader.Failure("no usable native cache directory: " + String.join(" and ", tried)
                    + (tried.size() == 1 ? " has " : " have ") + NativeLoader.CODE_PAGE_TAIL + " (" + charset
                    + "); set " + CACHE_ENV + " to a directory without such characters");
        }
        throw new NativeLoader.Failure("no usable native cache directory: " + String.join("; ", reasons) + "; set "
                + CACHE_ENV + " to a usable directory");
    }

    /** {@code null} when {@code root} is (now) a writable directory, else why not. Creates it ({@code 0700}). */
    private static String usable(Path root) {
        try {
            Files.createDirectories(root, attrs(root, "rwx------"));
        } catch (IOException | RuntimeException e) {
            return "cannot create it (" + e + ")";
        }
        if (!Files.isDirectory(root)) return "it is not a directory";
        if (!Files.isWritable(root)) return "it is not writable";
        return null;
    }

    /** Creates {@code dir} ({@code 0700}) when absent, then refuses it unless {@link #trust} accepts it. */
    private static void trustedDir(Path dir) {
        try {
            Files.createDirectory(dir, attrs(dir, "rwx------"));
        } catch (FileAlreadyExistsException e) {
            // exists (or another process just made it): trust() below decides whether it may be used
        } catch (IOException | RuntimeException e) {
            throw new NativeLoader.Failure("cannot create native cache directory " + dir + " (" + e + "); set "
                    + CACHE_ENV);
        }
        trust(dir);
    }

    /** POSIX only: refuses a directory that is a link, not a directory, not this user's, or writable by others. */
    private static void trust(Path dir) {
        String why = distrust(dir);
        if (why != null) {
            throw new NativeLoader.Failure("refusing native cache directory " + dir + ": " + why + "; set "
                    + CACHE_ENV);
        }
    }

    /** Why {@link #trust} would refuse {@code dir}, or null; always null on Windows (per-user profile and temp, D3). */
    private static String distrust(Path dir) {
        if (!posix(dir)) return null;
        String why = untrusted(dir);
        if (why == null && !Files.isDirectory(dir, LinkOption.NOFOLLOW_LINKS)) why = "it is not a directory";
        return why;
    }

    /** POSIX: why {@code p} (not followed) cannot be trusted (a link, another owner, group/world-writable), or null. */
    private static String untrusted(Path p) {
        if (!posix(p)) return null;
        try {
            PosixFileAttributes a = Files.readAttributes(p, PosixFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            String user = System.getProperty("user.name", "");
            Set<PosixFilePermission> perms = a.permissions();
            if (a.isSymbolicLink()) return "it is a symbolic link";
            if (!a.owner().getName().equals(user)) return "it is owned by " + a.owner().getName() + ", not " + user;
            if (perms.contains(PosixFilePermission.GROUP_WRITE) || perms.contains(PosixFilePermission.OTHERS_WRITE)) {
                return "it is group- or world-writable";
            }
            return null;
        } catch (IOException e) {
            return "cannot read its attributes (" + e + ")";
        }
    }

    private static boolean posix(Path p) {
        return p.getFileSystem().supportedFileAttributeViews().contains("posix");
    }

    private static FileAttribute<?>[] attrs(Path p, String mode) {
        if (!posix(p)) return new FileAttribute<?>[0];
        return new FileAttribute<?>[] {PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString(mode))};
    }

    /** A new {@code .pyjvm-<random>.tmp} in {@code dir} ({@code 0600}) holding {@code bytes}. */
    private static Path writeTemp(Path dir, byte[] bytes) {
        IOException last = null;
        for (int i = 0; i < TMP_ATTEMPTS; i++) {
            Path tmp = dir.resolve(".pyjvm-" + Long.toUnsignedString(Names.RANDOM.nextLong()) + ".tmp");
            try {
                Files.createFile(tmp, attrs(dir, "rw-------"));
            } catch (FileAlreadyExistsException e) {
                last = e;
                continue;
            } catch (IOException e) {
                last = e;
                break;
            }
            try {
                Files.write(tmp, bytes);
                return tmp;
            } catch (IOException e) {
                deleteQuietly(tmp);
                last = e;
                break;
            }
        }
        throw new NativeLoader.Failure("cannot write a native cache file in " + dir + " (" + last + "); set "
                + CACHE_ENV + " to a writable directory");
    }

    /** A hit refreshes the entry directory's mtime once a day (the 30-day cleanup reads it); best effort. */
    private static void touch(Path entry) {
        try {
            long now = System.currentTimeMillis();
            if (now - Files.getLastModifiedTime(entry).toMillis() > DAY_MS) {
                Files.setLastModifiedTime(entry, FileTime.fromMillis(now));
            }
        } catch (IOException | RuntimeException e) {
            // best effort: a read-only cache keeps working
        }
    }

    /**
     * After an extraction only, every error ignored: {@code .pyjvm-*.tmp} files older than a day in {@code entry}, and
     * other entry directories (32 hex digits, real directories, never links) idle for 30 days.
     */
    private static void cleanup(Path ext, Path entry) {
        long now = System.currentTimeMillis();
        try (DirectoryStream<Path> tmps = Files.newDirectoryStream(entry, ".pyjvm-*.tmp")) {
            for (Path p : tmps) if (idle(p, false, now, DAY_MS)) deleteQuietly(p);
        } catch (IOException | RuntimeException e) {
            // best effort
        }
        try (DirectoryStream<Path> entries = Files.newDirectoryStream(ext)) {
            for (Path d : entries) {
                if (!hex32(d.getFileName().toString()) || d.equals(entry) || !idle(d, true, now, ENTRY_MAX_AGE_MS)) {
                    continue;
                }
                try (DirectoryStream<Path> files = Files.newDirectoryStream(d)) {
                    for (Path f : files) deleteQuietly(f);
                } catch (IOException | RuntimeException e) {
                    // best effort
                }
                deleteQuietly(d);
            }
        } catch (IOException | RuntimeException e) {
            // best effort
        }
    }

    private static boolean hex32(String n) {
        return n.length() == 32 && n.chars().allMatch(ch -> ch >= '0' && ch <= '9' || ch >= 'a' && ch <= 'f');
    }

    /** Read now, links not followed: a plain file (or a directory) whose mtime is older than {@code age}. */
    private static boolean idle(Path p, boolean dir, long now, long age) {
        try {
            BasicFileAttributes a = Files.readAttributes(p, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            return (dir ? a.isDirectory() : a.isRegularFile()) && now - a.lastModifiedTime().toMillis() > age;
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }

    private static void deleteQuietly(Path p) {
        try {
            Files.deleteIfExists(p);
        } catch (IOException | RuntimeException e) {
            // best effort: a stale temp file goes at a later cleanup
        }
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("every JDK has SHA-256", e);
        }
    }
}
