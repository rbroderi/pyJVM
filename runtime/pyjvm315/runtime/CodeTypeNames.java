// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.Set;

/**
 * The attribute names of CPython's code type, for dir(types.CodeType), dir(code_object) and hasattr/getattr on the type
 * (C1 ticket 13b). unittest.mock builds spec_set=CodeType from dir(), and its __setattr__ (which ticket 13 made run) rejects
 * any name that dir() does not list; AsyncMock sets code_mock.co_flags. Measured with sorted(dir(types.CodeType)) on 3.13, 3.14
 * and 3.15: the lanes differ in co_branches (3.14+) and co_lnotab (3.13 and 3.14 only); dir() of the type and of an instance agree.
 */
final class CodeTypeNames {
    private CodeTypeNames() {}

    private static final String[] COMMON = {
        "_co_code_adaptive", "_varname_from_oparg", "co_argcount", "co_cellvars", "co_consts", "co_exceptiontable",
        "co_filename", "co_firstlineno", "co_flags", "co_freevars", "co_kwonlyargcount", "co_lines", "co_linetable", "co_name",
        "co_names", "co_nlocals", "co_positions", "co_posonlyargcount", "co_qualname", "co_stacksize", "co_varnames", "replace",
        "__replace__", "__delattr__", "__eq__", "__ge__", "__getattribute__", "__getstate__", "__gt__", "__hash__", "__init__",
        "__init_subclass__", "__le__", "__lt__", "__ne__", "__new__", "__reduce__", "__reduce_ex__", "__repr__", "__setattr__",
        "__sizeof__", "__str__", "__subclasshook__"};
    // co_code is left out of dir() on purpose: reading it raises NotImplementedError, which dis.dis() relies on to report that pyJVM
    // has no CPython bytecode, and inspect.getmembers() or mock.create_autospec() would crash on a name that dir() lists and getattr raises for.
    private static final Set<String> NAMES = Set.of(COMMON);

    /** co_branches exists from 3.14, co_lnotab on 3.13 and 3.14 (removed in 3.15). */
    static boolean isMember(String name) {
        if (name.equals("co_branches")) return LangVersion.atLeast(3, 14);
        if (name.equals("co_lnotab")) return !LangVersion.atLeast(3, 15);
        return NAMES.contains(name);
    }

    /** Adds the names dir() lists beyond the four every type gets. */
    static void addDir(Set<Object> names) {
        for (String n : COMMON) names.add(n);
        if (isMember("co_branches")) names.add("co_branches");
        if (isMember("co_lnotab")) names.add("co_lnotab");
    }

    /** The names of a code object that are methods, not values. */
    static boolean isMethod(String name) {
        return name.equals("co_lines") || name.equals("co_positions") || name.equals("co_branches") || name.equals("_varname_from_oparg");
    }

    /** The names of a code object that hold CPython bytecode data pyJVM does not have. */
    static boolean isBytecodeData(String name) {
        return name.equals("co_linetable") || name.equals("co_exceptiontable") || name.equals("co_lnotab") || name.equals("_co_code_adaptive");
    }
}
