# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate runtime/pyjvm315/runtime/SlotNames.java from CPython (C1 ticket 17).

For a fixed list of builtin types, every name in dir(T) whose value is a builtin callable is classified by CPython itself:

* ``W``: ``type(T.name)`` is ``wrapper_descriptor`` (a slot wrapper); bound to a value it is a ``method-wrapper``;
* ``M``: ``method_descriptor``; bound to a value it is a ``builtin_function_or_method``;
* ``B``: ``builtin_function_or_method`` already on the type (``__new__``, class methods such as ``dict.fromkeys``).

The script runs itself under each given interpreter (``--dump``), checks that every name classified by more than one
lane has the same kind on each of them, and writes the union. Each lane also checks that the value-bound form agrees
(``W`` gives ``method-wrapper``, ``M``/``B`` give ``builtin_function_or_method``). The output is sorted and carries no
interpreter path or patch version, so a rerun with any build of the same minor versions gives the same file.

Usage (one interpreter per lane, 3.13 is the minimum)::

    python tools/gen_slot_names.py --python PY313 --python PY314 --python PY315 [--out PATH] [--check]

``--check`` compares with the existing file instead of writing it (exit status 1 on a difference).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "runtime" / "pyjvm315" / "runtime" / "SlotNames.java"
KINDS = {"wrapper_descriptor": "W", "method_descriptor": "M", "builtin_function_or_method": "B"}
BOUND = {"W": "method-wrapper", "M": "builtin_function_or_method", "B": "builtin_function_or_method"}


def _samples():
    """(type name, type, a sample instance or None) for every type classified. Instances are made fresh per lane."""
    import types

    def gen():
        yield 1

    async def coro():
        return 1

    async def agen():
        yield 1

    def func():
        pass

    class Holder:
        def method(self):
            pass

    g, c, a = gen(), coro(), agen()
    out = [
        ("object", object, object()),
        ("type", type, None),   # an instance is a class: its own attributes shadow the metaclass's
        ("int", int, 1),
        ("bool", bool, True),
        ("float", float, 1.5),
        ("complex", complex, 1j),
        ("str", str, "a"),
        ("bytes", bytes, b"a"),
        ("bytearray", bytearray, bytearray(b"a")),
        ("list", list, [1]),
        ("tuple", tuple, (1,)),
        ("dict", dict, {1: 1}),
        ("set", set, {1}),
        ("frozenset", frozenset, frozenset({1})),
        ("range", range, range(1)),
        ("slice", slice, slice(1)),
        ("memoryview", memoryview, memoryview(b"a")),
        ("NoneType", type(None), None),
        ("generator", types.GeneratorType, g),
        ("coroutine", types.CoroutineType, c),
        ("async_generator", types.AsyncGeneratorType, a),
        ("function", types.FunctionType, func),
        ("method", types.MethodType, Holder().method),
        ("builtin_function_or_method", types.BuiltinFunctionType, len),
        ("method-wrapper", types.MethodWrapperType, object().__str__),
        ("wrapper_descriptor", types.WrapperDescriptorType, object.__init__),
        ("method_descriptor", types.MethodDescriptorType, str.join),
        ("property", property, property()),
        ("staticmethod", staticmethod, staticmethod(func)),
        ("classmethod", classmethod, classmethod(func)),
        ("super", super, super(int, 1)),
        ("BaseException", BaseException, BaseException()),
        ("code", types.CodeType, func.__code__),
        ("cell", types.CellType, (lambda x: lambda: x)(1).__closure__[0]),
        ("module", types.ModuleType, types),
        ("list_iterator", type(iter([])), iter([1])),
        ("tuple_iterator", type(iter(())), iter((1,))),
        ("range_iterator", type(iter(range(1))), iter(range(1))),
        ("dict_keyiterator", type(iter({})), iter({1: 1})),
        ("set_iterator", type(iter(set())), iter({1})),
        ("map", map, map(abs, [1])),
        ("filter", filter, filter(None, [1])),
        ("zip", zip, zip([1])),
        ("enumerate", enumerate, enumerate([1])),
        ("reversed", reversed, reversed([1])),
        ("dict_keys", type({}.keys()), {1: 1}.keys()),
        ("dict_values", type({}.values()), {1: 1}.values()),
        ("dict_items", type({}.items()), {1: 1}.items()),
    ]
    return out, (c, a)


def dump() -> dict:
    """This lane's classification: {type: {name: kind}}. Fails on a value-bound form that does not match its kind."""
    samples, (c, a) = _samples()
    table, problems = {}, []
    for tname, tp, inst in samples:
        assert tp.__name__ == tname, (tp.__name__, tname)
        kinds = {}
        for name in dir(tp):
            try:
                value = getattr(tp, name)
            except AttributeError:
                continue
            kind = KINDS.get(type(value).__name__)
            if kind is None:
                continue
            kinds[name] = kind
            if inst is not None and kind != "B" and name not in ("__init_subclass__", "__subclasshook__"):
                try:
                    bound = getattr(inst, name)
                except AttributeError:
                    continue
                if type(bound).__name__ != BOUND[kind]:
                    problems.append(f"{tname}.{name}: kind {kind} but bound {type(bound).__name__}")
        table[tname] = kinds
    c.close()
    a.aclose().close()
    if problems:
        raise SystemExit("value-bound forms disagree:\n" + "\n".join(problems))
    return {"version": "%d.%d" % sys.version_info[:2], "table": table}


def merge(lanes: list[dict]) -> tuple[dict, list[str]]:
    merged: dict[str, dict[str, str]] = {}
    origin: dict[tuple[str, str], str] = {}
    conflicts = []
    for lane in lanes:
        for tname, kinds in lane["table"].items():
            into = merged.setdefault(tname, {})
            for name, kind in kinds.items():
                if name in into and into[name] != kind:
                    conflicts.append(f"{tname}.{name}: {into[name]} on {origin[tname, name]}, {kind} on {lane['version']}")
                    continue
                into.setdefault(name, kind)
                origin.setdefault((tname, name), lane["version"])
    return merged, conflicts


def any_table(merged: dict) -> dict:
    """Names whose kind is the same on every classified type that has them: the answer for a type not in the table."""
    seen: dict[str, set] = {}
    for kinds in merged.values():
        for name, kind in kinds.items():
            seen.setdefault(name, set()).add(kind)
    return {name: next(iter(ks)) for name, ks in seen.items() if len(ks) == 1 and name.startswith("__")}


def _java_rows(kinds: dict) -> list[str]:
    rows = []
    for k in "WMB":
        names = sorted(n for n, kind in kinds.items() if kind == k)
        if names:
            rows.append(k + " " + " ".join(names))
    return rows


def emit(merged: dict, versions: list[str]) -> str:
    lines = [
        "// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception",
        "// GENERATED by tools/gen_slot_names.py from CPython " + ", ".join(versions) + " (C1 ticket 17). Do not edit: rerun the script.",
        "package pyjvm315.runtime;",
        "",
        "import java.util.HashMap;",
        "",
        "/**",
        " * CPython's kind of each builtin callable named in {@code dir(T)} for a fixed list of builtin types: a slot wrapper",
        " * ({@code wrapper_descriptor} on the type, {@code method-wrapper} bound to a value), a {@code method_descriptor}",
        " * ({@code builtin_function_or_method} bound), or a {@code builtin_function_or_method} already on the type. The lanes",
        " * agree on every name they share; a name present on some lanes only is listed once.",
        " */",
        "final class SlotNames {",
        "    private SlotNames() {}",
        "",
        "    static final byte NONE = 0, WRAPPER = 1, METHOD = 2, BUILTIN = 3;",
        "    private static final Byte W = WRAPPER, M = METHOD, B = BUILTIN;",
        "    private static final HashMap<String, HashMap<String, Byte>> TABLE = new HashMap<>();",
        "    /** Names whose kind is the same on every listed type that has them: used for a type that is not listed. */",
        "    private static final HashMap<String, Byte> ANY = new HashMap<>();",
        "",
        "    private static void put(HashMap<String, Byte> into, String... rows) {",
        "        for (String row : rows) {",
        "            Byte kind = row.charAt(0) == 'W' ? W : row.charAt(0) == 'M' ? M : B;",
        "            for (String name : row.substring(2).split(\" \")) into.put(name, kind);",
        "        }",
        "    }",
        "    private static void type(String name, String... rows) {",
        "        HashMap<String, Byte> kinds = new HashMap<>();",
        "        put(kinds, rows);",
        "        TABLE.put(name, kinds);",
        "    }",
        "",
        "    static {",
    ]
    for tname in sorted(merged):
        rows = _java_rows(merged[tname])
        lines.append("        type(" + ", ".join(json.dumps(x) for x in [tname] + rows) + ");")
    any_rows = _java_rows(any_table(merged))
    lines.append("        put(ANY, " + ", ".join(json.dumps(x) for x in any_rows) + ");")
    lines += [
        "    }",
        "",
        "    /** Whether {@code type} is one of the classified types. */",
        "    static boolean listed(String type) { return TABLE.containsKey(type); }",
        "",
        "    /** The kind of {@code type.name}: WRAPPER, METHOD, BUILTIN, or NONE when CPython's dir(type) has no such builtin callable. */",
        "    static byte kind(String type, String name) {",
        "        HashMap<String, Byte> kinds = TABLE.get(type);",
        "        Byte kind = (kinds != null ? kinds : ANY).get(name);",
        "        return kind == null ? NONE : kind;",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dump", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--python", action="append", default=[], help="a lane's CPython (give each lane once)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="compare with --out instead of writing it")
    ns = ap.parse_args(argv)
    if ns.dump:
        json.dump(dump(), sys.stdout, sort_keys=True)
        return 0
    if not ns.python:
        ap.error("give at least one --python")
    lanes = []
    for exe in ns.python:
        run = subprocess.run([exe, "-I", str(Path(__file__).resolve()), "--dump"], capture_output=True, text=True, timeout=300)
        if run.returncode != 0:
            print(f"{exe}: {run.stderr.strip()}", file=sys.stderr)
            return 2
        lanes.append(json.loads(run.stdout))
    versions = sorted({lane["version"] for lane in lanes}, key=lambda v: tuple(map(int, v.split("."))))
    if len(versions) != len(lanes):
        ap.error("each lane must be a different minor version")
    merged, conflicts = merge(sorted(lanes, key=lambda lane: tuple(map(int, lane["version"].split(".")))))
    if conflicts:
        print("lanes disagree:\n" + "\n".join(conflicts), file=sys.stderr)
        return 3
    text = emit(merged, versions)
    if ns.check:
        same = ns.out.exists() and ns.out.read_text(encoding="utf-8") == text
        print(("up to date: " if same else "DIFFERS: ") + str(ns.out))
        return 0 if same else 1
    ns.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {ns.out} ({', '.join(versions)}; {sum(len(k) for k in merged.values())} names in {len(merged)} types)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
