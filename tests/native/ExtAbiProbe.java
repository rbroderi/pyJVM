// SPDX-License-Identifier: GPL-3.0-or-later
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.io.PrintStream;
import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemoryLayout;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.foreign.ValueLayout;
import java.lang.invoke.MethodHandle;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;

/**
 * Test-only probe for the Q2 E3 classes ({@code ExtAbi}, {@code ExtModule}). Compiled by tests/test_ext_abi.py against the
 * built runtime; prints UTF-8 lines on stdout.
 *
 * <pre>
 * py              runs the compiled program ConformanceMain, then prints on stderr (the program's own stdout is flushed
 *                 only at exit) "probe: frames N", "probe: globals N", "probe: upcalls N", "probe: find_calls n=c,..." (ExtFinder's
 *                 descriptor searches per name), "probe: libraries N" (extension
 *                 libraries opened) and, for each opened fixture library, "probe: init_calls N" (its own count)
 * direct          as py, with a module "abiprobe" the program imports: upcalls() (ExtAbi.UPCALLS), frames() (Q2 E4)
 * sizes lib       "runtime <5 sizes>" from ExtAbi's layouts, "library <5 sizes>" from the fixture's pyjvm_abifix_sizes
 * outside         every API entry called with no extension call running: "<entry> <result> <error text>"
 * stale           every handle-taking entry called, inside a call, with a handle of a finished call, with 0 and with
 *                 an unknown global: "<entry> <case> <result> <error text>"
 * </pre>
 */
public final class ExtAbiProbe {
    private ExtAbiProbe() {}

    private static final PrintStream OUT = new PrintStream(System.out, true, StandardCharsets.UTF_8);
    private static final Linker LINKER = Linker.nativeLinker();

    public static void main(String[] args) throws Throwable {
        String mode = args.length == 0 ? "" : args[0];
        switch (mode) {
            case "py" -> py();
            case "direct" -> direct();
            case "sizes" -> sizes(args[1]);
            case "outside" -> outside();
            case "stale" -> stale();
            default -> {
                OUT.println("usage: py | direct | sizes lib | outside | stale");
                System.exit(2);
            }
        }
    }

    private static void py() throws Throwable {
        try {
            Class.forName("ConformanceMain").getMethod("main", String[].class).invoke(null, (Object) new String[0]);
        } catch (InvocationTargetException e) {
            throw e.getCause();
        }
        PrintStream err = new PrintStream(System.err, true, StandardCharsets.UTF_8);
        err.println("probe: frames " + ExtAbi.framesOpen());
        err.println("probe: globals " + ExtAbi.liveGlobals());
        err.println("probe: upcalls " + ExtAbi.UPCALLS.get());
        StringBuilder finds = new StringBuilder();
        new java.util.TreeMap<>(ExtFinder.FIND_CALLS).forEach((n, c) -> finds.append(finds.isEmpty() ? "" : ",").append(n).append('=').append(c.get()));
        err.println("probe: find_calls " + finds);
        List<Path> opened = ExtModule.openedLibraries();
        err.println("probe: libraries " + opened.size());
        for (Path p : opened) {
            SymbolLookup l = SymbolLookup.libraryLookup(p, Arena.global());
            MemorySegment fn = l.find("pyjvm_abifix_init_calls").orElse(null);
            if (fn == null) continue;
            MethodHandle calls = LINKER.downcallHandle(fn, FunctionDescriptor.of(JAVA_LONG));
            err.println("probe: init_calls " + (long) calls.invokeExact());
        }
    }

    /**
     * {@code py} with a module {@code abiprobe} the program can import: {@code upcalls()} is {@code ExtAbi.UPCALLS},
     * {@code frames()} is {@code ExtAbi.framesOpen()}. The program (tests/test_ext_direct.py) calls every direct-path
     * function 1,000 times and prints the counter before and after each run of calls.
     */
    @SuppressWarnings("unchecked")
    private static void direct() throws Throwable {
        Field f = ExtensionRegistry.class.getDeclaredField("BUILTIN");
        f.setAccessible(true);
        ((Map<String, Supplier<PyModule>>) f.get(null)).put("abiprobe", () -> {
            PyModule m = new PyModule("abiprobe", "pyjvm315.runtime.ExtAbiProbe");
            NativeTypes.fn(m, "upcalls", (a, k) -> ExtAbi.UPCALLS.get());
            NativeTypes.fn(m, "frames", (a, k) -> ExtAbi.framesOpen());
            return m;
        });
        py();
    }

    private static void sizes(String lib) throws Throwable {
        OUT.println("runtime " + ExtAbi.API_LAYOUT.byteSize() + " " + ExtAbi.MODULE_DEF.byteSize() + " " + ExtAbi.FUNCTION_DEF.byteSize()
            + " " + ExtAbi.EXCEPTION_DEF.byteSize() + " " + ExtAbi.BUF.byteSize());
        SymbolLookup l = SymbolLookup.libraryLookup(Path.of(lib), Arena.global());
        MethodHandle h = LINKER.downcallHandle(l.find("pyjvm_abifix_sizes").orElseThrow(), FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_LONG));
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(JAVA_LONG, 8);
            long n = (long) h.invokeExact(out, 8L);
            StringBuilder sb = new StringBuilder("library");
            for (long i = 0; i < n; i++) sb.append(' ').append(out.getAtIndex(JAVA_LONG, i));
            OUT.println(sb);
        }
    }

    private static MethodHandle entry(ExtAbi.Entry e) {
        MemorySegment api = ExtAbi.api().reinterpret(ExtAbi.API_LAYOUT.byteSize());
        MemorySegment fn = api.get(ADDRESS, ExtAbi.offset(ExtAbi.API_LAYOUT, e.name()));
        return LINKER.downcallHandle(fn, e.fd());
    }

    /** Arguments for one entry: handle parameters get {@code handle}, pointers a zeroed scratch block, numbers 0. */
    private static Object[] arguments(ExtAbi.Entry e, long handle, MemorySegment scratch) {
        List<MemoryLayout> params = e.fd().argumentLayouts();
        Object[] out = new Object[params.size()];
        for (int i = 0; i < out.length; i++) {
            MemoryLayout p = params.get(i);
            if ((e.handles() & (1 << i)) != 0) out[i] = handle;
            else if (p instanceof ValueLayout.OfLong) out[i] = 0L;
            else if (p instanceof ValueLayout.OfInt) out[i] = 0;
            else if (p instanceof ValueLayout.OfByte) out[i] = (byte) 0;
            else if (p instanceof ValueLayout.OfDouble) out[i] = 0.0;
            else out[i] = scratch;
        }
        return out;
    }

    private static String text(PyException p) {
        return p == null ? "(none)" : p.typeName + ": " + PyRuntime.pyStr(p.value);
    }

    private static void outside() throws Throwable {
        MemorySegment scratch = Arena.global().allocate(64);
        for (ExtAbi.Entry e : ExtAbi.ENTRIES) {
            Object r = entry(e).invokeWithArguments(arguments(e, 1L, scratch));
            OUT.println(e.name() + " " + (r == null ? "void" : r) + " " + text(ExtAbi.takeOutside()));
        }
        OUT.println("frames " + ExtAbi.framesOpen());
    }

    private static void stale() throws Throwable {
        MemorySegment scratch = Arena.global().allocate(64);
        long old = ExtAbi.inFrame(f -> f.add("from a finished call"));
        List<String> lines = new ArrayList<>();
        for (ExtAbi.Entry e : ExtAbi.ENTRIES) {
            if (e.handles() == 0) continue;
            MethodHandle h = entry(e);
            long[][] cases = {{old}, {0L}, {ExtAbi.GLOBAL_BIT | 0x7FFF_FFFFL}};
            String[] names = {"finished", "zero", "global"};
            for (int c = 0; c < cases.length; c++) {
                long handle = cases[c][0];
                String name = names[c];
                lines.add(ExtAbi.inFrame(f -> {
                    try {
                        Object r = h.invokeWithArguments(arguments(e, handle, scratch));
                        String line = e.name() + " " + name + " " + (r == null ? "void" : r) + " " + text(f.pending);
                        f.pending = null;
                        return line;
                    } catch (Throwable t) {
                        return e.name() + " " + name + " threw " + t;
                    }
                }));
            }
        }
        for (String line : lines) OUT.println(line);
        OUT.println("frames " + ExtAbi.framesOpen());
        OUT.println("globals " + ExtAbi.liveGlobals());
    }
}
