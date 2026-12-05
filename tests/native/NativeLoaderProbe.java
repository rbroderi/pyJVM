// SPDX-License-Identifier: GPL-3.0-or-later
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.PrintStream;
import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodHandles;
import java.lang.invoke.MethodType;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Test-only probe for {@link NativeLoader}: compiled by tests/test_native_loader.py together with NativeLoader.java
 * alone, so it runs where the Python runtime does not. Prints key=value lines (UTF-8) and exits 0, or 3 with
 * failure=message on a NativeLoader.Failure.
 *
 * <pre>
 * [--props file] platform | load dir stem | twice dir stem | hold dir stem | open file
 * </pre>
 * --props: a UTF-8 file of key=value lines set as system properties before the mode runs. open: the argument is a
 * UTF-8 file holding one path. hold: prints ready after loading, then reads stdin to EOF. The mode= line of load,
 * twice and hold is in-place, cache (the resource is inside an archive) or absent; whether a cache answer was
 * extracted or reused is in the PYJVM_NATIVE_TRACE line.
 */
public final class NativeLoaderProbe {
    private static PrintStream out;

    private NativeLoaderProbe() {}

    public static void main(String[] args) throws Throwable {
        out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, StandardCharsets.UTF_8);
        int i = 0;
        if (args.length >= 2 && args[0].equals("--props")) {
            for (String line : Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8)) {
                int eq = line.indexOf('=');
                if (eq > 0) System.setProperty(line.substring(0, eq), line.substring(eq + 1));
            }
            i = 2;
        }
        if (i >= args.length) throw new IllegalArgumentException("usage: [--props file] <mode> ...");
        int code = 0;
        try {
            run(args[i], args, i + 1);
        } catch (NativeLoader.Failure f) {
            out.println("failure=" + f.getMessage());
            code = 3;
        }
        out.flush();
        System.exit(code);
    }

    private static void run(String mode, String[] a, int at) throws Throwable {
        switch (mode) {
            case "platform" -> {
                out.println("jnu=" + System.getProperty("sun.jnu.encoding"));
                out.println("platform=" + NativeLoader.platform());
            }
            case "load" -> {
                Path p = located(a[at], a[at + 1]);
                if (p != null) exercise(NativeLoader.open(p));
            }
            case "twice" -> {
                Path p1 = located(a[at], a[at + 1]);
                if (p1 == null) return;
                Path p2 = NativeLoader.locate(NativeLoaderProbe.class, a[at], a[at + 1]);
                out.println("same_path=" + (p1 != null && p1.equals(p2)));
                SymbolLookup l1 = NativeLoader.open(p1);
                SymbolLookup l2 = NativeLoader.open(p2);
                out.println("bump1=" + bump(l1));
                out.println("bump2=" + bump(l2));
            }
            case "hold" -> {
                Path p = located(a[at], a[at + 1]);
                if (p == null) return;
                exercise(NativeLoader.open(p));
                out.println("ready");
                out.flush();
                System.in.readAllBytes();
            }
            case "open" -> {
                String text = Files.readString(Path.of(a[at]), StandardCharsets.UTF_8);
                if (text.endsWith("\r\n")) text = text.substring(0, text.length() - 2);
                else if (text.endsWith("\n")) text = text.substring(0, text.length() - 1);
                Path p = Path.of(text);
                SymbolLookup lib = NativeLoader.open(p);
                out.println("opened=" + p);
                exercise(lib);
            }
            default -> throw new IllegalArgumentException("unknown mode " + mode);
        }
    }

    private static Path located(String dir, String stem) {
        Path p = NativeLoader.locate(NativeLoaderProbe.class, dir, stem);
        out.println("expected=" + NativeLoader.expected(NativeLoaderProbe.class, dir, stem));
        out.println("path=" + (p == null ? "absent" : p.toString()));
        out.println("mode=" + (p == null ? "absent" : inArchive(dir, stem) ? "cache" : "in-place"));
        return p;
    }

    /** The resource is not a plain file (a jar entry): NativeLoader answered from its extraction cache. */
    private static boolean inArchive(String dir, String stem) {
        String name = dir + "/" + NativeLoader.platform() + "/" + NativeLoader.fileName(stem);
        URL u = NativeLoaderProbe.class.getResource(name);
        return u != null && !"file".equals(u.getProtocol());
    }

    private static MethodHandle handle(SymbolLookup lib, String name, FunctionDescriptor d) {
        MemorySegment sym = lib.find(name).orElseThrow(() -> new IllegalStateException("symbol " + name + " not found"));
        return Linker.nativeLinker().downcallHandle(sym, d);
    }

    private static long bump(SymbolLookup lib) throws Throwable {
        MethodHandle h = handle(lib, "pyjvm_testlib_bump", FunctionDescriptor.of(JAVA_LONG));
        return (long) h.invokeExact();
    }

    static long twice(long x) {
        return x * 2;
    }

    private static void exercise(SymbolLookup lib) throws Throwable {
        MethodHandle abi = handle(lib, "pyjvm_testlib_abi", FunctionDescriptor.of(JAVA_INT));
        out.println("abi=" + (int) abi.invokeExact());
        MethodHandle add = handle(lib, "pyjvm_testlib_add", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT));
        out.println("add=" + (int) add.invokeExact(2, 3));
        MethodHandle sum = handle(lib, "pyjvm_testlib_sum", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_LONG));
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment data = arena.allocate(5);
            for (int k = 0; k < 5; k++) data.set(JAVA_BYTE, k, (byte) (k + 10));
            out.println("sum=" + (long) sum.invokeExact(data, 5L));
        }
        MethodHandle apply = handle(lib, "pyjvm_testlib_apply", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_LONG));
        MethodHandle target = MethodHandles.lookup().findStatic(NativeLoaderProbe.class, "twice",
                MethodType.methodType(long.class, long.class));
        MemorySegment stub = Linker.nativeLinker().upcallStub(target, FunctionDescriptor.of(JAVA_LONG, JAVA_LONG), Arena.global());
        out.println("apply=" + (long) apply.invokeExact(stub, 21L));
        out.println("bump=" + bump(lib));
    }
}
