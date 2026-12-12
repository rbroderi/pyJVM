# SPDX-License-Identifier: GPL-3.0-or-later
"""The extension descriptor and the signature string, for the build tool (R1-02; design D3 and D4).

This is the Python twin of the runtime's ``ExtDescriptor`` / ``ExtSignature`` / ``ExtJson`` (Java): the build tool must
refuse exactly what the runtime refuses, with the same offset and the same text. ``parse_signature`` raises
``SignatureError`` (a ``ValueError``) with the offset of the first bad character; ``validate`` raises ``ValueError``
``"<json path>: <what>"``, the same ``<path>: <what>`` the runtime puts after ``bad extension descriptor <origin>: ``.
``loads`` reads descriptor JSON as strictly as the runtime does. ``dump`` writes the canonical form: sorted keys, two-space
indent, ASCII, a trailing newline.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

SCALARS = {
    "i8": (1, True), "i16": (2, True), "i32": (4, True), "i64": (8, True), "isize": (8, True),
    "u8": (1, False), "u16": (2, False), "u32": (4, False), "u64": (8, False), "usize": (8, False),
    "f32": (4, True), "f64": (8, True),
    "bool": (0, False), "str": (0, False), "bytes": (0, False), "obj": (0, False),
}
INTEGERS = ("i8", "i16", "i32", "i64", "isize", "u8", "u16", "u32", "u64", "usize")
FLOATS = ("f32", "f64")
TAGS = ("linux-x86_64", "linux-aarch64", "macos-aarch64", "windows-x86_64")
BASES = ("BaseException", "Exception", "TypeError", "ValueError", "OverflowError", "ZeroDivisionError", "ArithmeticError",
         "RuntimeError", "NotImplementedError", "KeyError", "IndexError", "LookupError", "AttributeError", "NameError",
         "AssertionError", "BufferError", "EOFError", "ImportError", "MemoryError", "StopIteration", "OSError",
         "FileNotFoundError", "FileExistsError", "PermissionError", "TimeoutError", "InterruptedError", "IsADirectoryError",
         "NotADirectoryError", "BrokenPipeError", "ConnectionError", "SystemError")
MAX_DEPTH = 64


# ---- the signature string (D4) ----------------------------------------------------------------------------------------

class SignatureError(ValueError):
    """A malformed signature: ``offset`` is the index of the first bad character (the text length when it ends early)."""

    def __init__(self, offset: int, what: str):
        super().__init__(f"{what} at offset {offset}")
        self.offset = offset
        self.what = what


@dataclass(frozen=True)
class Type:
    scalar: str
    vec: bool = False
    opt: bool = False

    @property
    def text(self) -> str:
        base = f"vec<{self.scalar}>" if self.vec else self.scalar
        return f"opt<{base}>" if self.opt else base


@dataclass(frozen=True)
class Param:
    name: str
    type: Type
    positional_only: bool
    keyword_only: bool
    has_default: bool
    default: Any = None


@dataclass(frozen=True)
class Signature:
    params: tuple[Param, ...]
    ret: Type | None
    raises: bool


def _describe(c: str) -> str:
    return f"U+{ord(c):04X}" if ord(c) < 0x20 or ord(c) >= 0x7F else f"'{c}'"


def _ident_start(c: str) -> bool:
    return ("A" <= c <= "Z") or ("a" <= c <= "z") or c == "_"


def _ident_part(c: str) -> bool:
    return _ident_start(c) or ("0" <= c <= "9")


def _is_integer(w: str) -> bool:
    i = 1 if w.startswith("-") else 0
    if i >= len(w):
        return False
    if w[i] == "0":
        return len(w) == i + 1 and i == 0
    return all("0" <= c <= "9" for c in w[i:])


def _is_float(w: str) -> bool:
    if w in ("inf", "-inf", "nan"):
        return True
    i, n = 0, len(w)
    if i < n and w[i] == "-":
        i += 1
    d0 = i
    while i < n and "0" <= w[i] <= "9":
        i += 1
    if i == d0:
        return False
    frac = exp = False
    if i < n and w[i] == ".":
        frac = True
        i += 1
        f0 = i
        while i < n and "0" <= w[i] <= "9":
            i += 1
        if i == f0:
            return False
    if i < n and w[i] in "eE":
        exp = True
        i += 1
        if i < n and w[i] in "+-":
            i += 1
        e0 = i
        while i < n and "0" <= w[i] <= "9":
            i += 1
        if i == e0:
            return False
    return i == n and (frac or exp)


def _bounds(scalar: str) -> tuple[int, int]:
    width, signed = SCALARS[scalar]
    bits = width * 8
    return (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)


class _SignatureParser:
    def __init__(self, text: str):
        self.s = text
        self.pos = 0

    def bad(self, at: int, what: str) -> SignatureError:
        return SignatureError(at, what)

    def expected(self, what: str) -> SignatureError:
        if self.pos >= len(self.s):
            return self.bad(self.pos, f"expected {what}, found end of text")
        return self.bad(self.pos, f"expected {what}, found {_describe(self.s[self.pos])}")

    def at(self, c: str) -> bool:
        return self.pos < len(self.s) and self.s[self.pos] == c

    def ident(self) -> str:
        start = self.pos
        if self.pos < len(self.s) and _ident_start(self.s[self.pos]):
            self.pos += 1
            while self.pos < len(self.s) and _ident_part(self.s[self.pos]):
                self.pos += 1
        return self.s[start:self.pos]

    def run(self) -> Signature:
        s = self.s
        if not self.at("("):
            raise self.expected("'('")
        self.pos += 1
        params: list[Param] = []
        slash = star = default_seen = False
        if self.at(")"):
            self.pos += 1
        else:
            while True:
                item_at = self.pos
                if self.at("/"):
                    if slash:
                        raise self.bad(item_at, "'/' may appear only once")
                    if star:
                        raise self.bad(item_at, "'/' may not follow '*'")
                    if not params:
                        raise self.bad(item_at, "'/' needs a parameter before it")
                    slash = True
                    self.pos += 1
                    params = [Param(p.name, p.type, True, False, p.has_default, p.default) for p in params]
                elif self.at("*"):
                    if star:
                        raise self.bad(item_at, "'*' may appear only once")
                    star = True
                    self.pos += 1
                    if not self.at(","):
                        raise self.expected("',' after '*' and then a keyword-only parameter")
                    self.pos += 1
                    if not (self.pos < len(s) and _ident_start(s[self.pos])):
                        raise self.expected("a keyword-only parameter name after '*'")
                    continue
                else:
                    if not (self.pos < len(s) and _ident_start(s[self.pos])):
                        raise self.expected("a parameter name, '/' or '*'")
                    name = self.ident()
                    if any(p.name == name for p in params):
                        raise self.bad(item_at, f"duplicate parameter name '{name}'")
                    if not self.at(":"):
                        raise self.expected("':' after the parameter name")
                    self.pos += 1
                    typ = self.type()
                    has_default = False
                    default: Any = None
                    if self.at("="):
                        self.pos += 1
                        default = self.literal(typ, self.pos)
                        has_default = True
                    if not star:
                        if has_default:
                            default_seen = True
                        elif default_seen:
                            raise self.bad(item_at, f"parameter '{name}' without a default follows a parameter with a default")
                    params.append(Param(name, typ, False, star, has_default, default))
                if self.at(","):
                    self.pos += 1
                    continue
                if self.at(")"):
                    self.pos += 1
                    break
                raise self.expected("',' or ')'")
        if not s.startswith("->", self.pos):
            raise self.expected("'->'")
        self.pos += 2
        if s.startswith("unit", self.pos) and not (self.pos + 4 < len(s) and _ident_part(s[self.pos + 4])):
            self.pos += 4
            ret = None
        else:
            ret = self.type()
        raises = False
        if self.at("!"):
            raises = True
            self.pos += 1
        if self.pos != len(s):
            raise self.bad(self.pos, f"unexpected text after the signature, found {_describe(s[self.pos])}")
        return Signature(tuple(params), ret, raises)

    def type(self) -> Type:
        at = self.pos
        word = self.ident()
        if not word:
            raise self.expected("a type")
        if word == "vec":
            return self.vec_rest()
        if word == "opt":
            if not self.at("<"):
                raise self.expected("'<' after 'opt'")
            self.pos += 1
            inner_at = self.pos
            w = self.ident()
            self.pos = inner_at
            if w == "opt":
                raise self.bad(inner_at, "opt<opt<...>> is not allowed")
            if w == "vec":
                self.ident()
                inner = self.vec_rest()
            else:
                sc = self.scalar_word(inner_at)
                if sc == "obj":
                    raise self.bad(inner_at, "opt<obj> is not allowed")
                inner = Type(sc)
            if not self.at(">"):
                raise self.expected("'>'")
            self.pos += 1
            return Type(inner.scalar, inner.vec, True)
        return Type(self.scalar_word(at))

    def vec_rest(self) -> Type:
        if not self.at("<"):
            raise self.expected("'<' after 'vec'")
        self.pos += 1
        inner_at = self.pos
        inner = self.scalar_word(inner_at)
        if inner not in INTEGERS and inner not in FLOATS:
            raise self.bad(inner_at, f"vec<{inner}> is not allowed: vec takes an integer or float type")
        if inner == "u8":
            raise self.bad(inner_at, "vec<u8> is not allowed: use bytes")
        if not self.at(">"):
            raise self.expected("'>'")
        self.pos += 1
        return Type(inner, True)

    def scalar_word(self, at: int) -> str:
        self.pos = at
        w = self.ident()
        if not w:
            raise self.expected("a type")
        if w not in SCALARS:
            raise self.bad(at, f"unknown type '{w}'")
        return w

    def literal(self, typ: Type, at: int) -> Any:
        s = self.s
        if self.pos >= len(s):
            raise self.expected("a default value")
        if s[self.pos] == '"':
            return self.string_literal(typ, at)
        start = self.pos
        while self.pos < len(s) and s[self.pos] not in ",)":
            self.pos += 1
        word = s[start:self.pos]
        if word == "None":
            if not typ.opt:
                raise self.bad(at, "default None needs an opt<...> parameter")
            return None
        if word in ("True", "False"):
            if typ.vec or typ.scalar != "bool":
                raise self.bad(at, f"default {word} does not fit type {typ.text}")
            return word == "True"
        if _is_integer(word):
            if typ.vec or typ.scalar not in INTEGERS:
                raise self.bad(at, f"default {word} does not fit type {typ.text}")
            value = int(word)
            low, high = _bounds(typ.scalar)
            if not low <= value <= high:
                raise self.bad(at, f"default {word} is outside the range of {typ.scalar}")
            return value
        if _is_float(word):
            if typ.vec or typ.scalar not in FLOATS:
                raise self.bad(at, f"default {word} does not fit type {typ.text}")
            value = float(word)
            if value in (float("inf"), float("-inf")) and word not in ("inf", "-inf"):
                raise self.bad(at, f"default {word} is outside the range of a double")
            return value
        if not word:
            raise self.expected("a default value")
        raise self.bad(at, f"bad default value '{word}'")

    def string_literal(self, typ: Type, at: int) -> str:
        s = self.s
        start = self.pos
        self.pos += 1
        while True:
            if self.pos >= len(s):
                raise self.bad(self.pos, "unterminated string default")
            c = s[self.pos]
            if c == '"':
                self.pos += 1
                break
            if ord(c) < 0x20 or ord(c) >= 0x7F:
                raise self.bad(self.pos, f"character {_describe(c)} in a string default; use a \\u escape")
            if c != "\\":
                self.pos += 1
                continue
            self.pos += 1
            if self.pos >= len(s):
                raise self.bad(self.pos, "unterminated string default")
            e = s[self.pos]
            if e == "u":
                for i in range(1, 5):
                    h = s[self.pos + i] if self.pos + i < len(s) else ""
                    if not (h != "" and h in "0123456789abcdefABCDEF"):
                        raise self.bad(min(self.pos + i, len(s)), "invalid \\u escape in a string default")
                self.pos += 5
            elif e in '"\\/bfnrt':
                self.pos += 1
            else:
                raise self.bad(self.pos, f"invalid escape {_describe(e)} in a string default")
        if typ.vec or typ.scalar != "str":
            raise self.bad(at, f"a string default does not fit type {typ.text}")
        return loads(s[start:self.pos])


def parse_signature(text: str) -> Signature:
    """Parse a D4 signature string; ``SignatureError`` (with ``offset`` and ``what``) for anything else."""
    return _SignatureParser(text).run()


# ---- JSON, as strict as the runtime's reader --------------------------------------------------------------------------

def _no_constant(name: str) -> Any:
    raise ValueError(f"invalid JSON: {name} is not a JSON value")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f'invalid JSON: duplicate key "{key}"')
        out[key] = value
    return out


def _int(text: str) -> int:
    value = int(text)
    if not -(1 << 63) <= value < (1 << 63):
        raise ValueError(f"invalid JSON: integer {text} is outside the range of a 64-bit integer")
    return value


def _float(text: str) -> float:
    value = float(text)
    if value in (float("inf"), float("-inf")):
        raise ValueError(f"invalid JSON: number {text} is outside the range of a double")
    return value


def _depth(value: Any) -> int:
    if isinstance(value, dict):
        return 1 + max((_depth(v) for v in value.values()), default=0)
    if isinstance(value, list):
        return 1 + max((_depth(v) for v in value), default=0)
    return 0


def loads(text: str) -> Any:
    """JSON text to Python objects, refusing what the runtime's ``ExtJson`` refuses: duplicate keys, ``NaN`` and
    ``Infinity``, integers outside 64 bits, numbers outside ``double``, nesting deeper than 64, a byte order mark,
    and text after the value. ``ValueError`` otherwise."""
    if text.startswith("\ufeff"):
        raise ValueError("invalid JSON: byte order mark")
    try:
        value = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant, parse_int=_int, parse_float=_float)
    except RecursionError as exc:
        raise ValueError(f"invalid JSON: nesting deeper than {MAX_DEPTH}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc.msg} at offset {exc.pos}") from exc
    if _depth(value) > MAX_DEPTH:
        raise ValueError(f"invalid JSON: nesting deeper than {MAX_DEPTH}")
    return value


# ---- the descriptor (D3) ----------------------------------------------------------------------------------------------

_KEYS = ("schema", "module", "kind", "abi", "version", "doc", "libraries", "functions", "exceptions")
_FUNCTION_KEYS = ("name", "signature", "doc", "path")
_EXCEPTION_KEYS = ("name", "base", "doc")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ABI = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_LIBRARY_FILE = re.compile(r"[A-Za-z0-9_+-][A-Za-z0-9._+-]*")


def _quote(s: str) -> str:
    return f"'{s}'"


def _object(value: Any, path: str, keys: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{path}: must be a JSON object")
    for key in value:
        if key not in keys:
            raise ValueError(f"{path}: unknown key {_quote(key)}")
    for key in keys:
        if key not in value:
            raise ValueError(f"{path}: missing key {_quote(key)}")
    return value


def _string(value: Any, path: str, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{path}: {what}")
    return value


def _doc(value: Any, path: str) -> None:
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{path}: must be a string or null")


def validate(obj: Any) -> None:
    """Check a parsed descriptor against every rule of D3 and D4; ``ValueError("<json path>: <what>")`` for the first
    broken rule. Returns None."""
    top = _object(obj, "$", _KEYS)
    schema = top["schema"]
    if isinstance(schema, bool) or not isinstance(schema, int) or schema != 0:
        raise ValueError("$.schema: must be the integer 0")
    module_rule = "must be a module name (letters, digits and '_', not starting with a digit)"
    module = _string(top["module"], "$.module", module_rule)
    if not _NAME.fullmatch(module):
        raise ValueError(f"$.module: {module_rule}")
    if top["kind"] != "pyjvm" or not isinstance(top["kind"], str):
        raise ValueError("$.kind: must be 'pyjvm'")
    abi_rule = "must be '<major>.<minor>' (decimal numbers)"
    if not _ABI.fullmatch(_string(top["abi"], "$.abi", abi_rule)):
        raise ValueError(f"$.abi: {abi_rule}")
    if _string(top["version"], "$.version", "must be a non-empty string") == "":
        raise ValueError("$.version: must be a non-empty string")
    _doc(top["doc"], "$.doc")
    _libraries(top["libraries"])
    names: set[str] = set()
    _functions(top["functions"], names)
    _exceptions(top["exceptions"], names)


def _libraries(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValueError("$.libraries: must be a JSON object")
    if not value:
        raise ValueError("$.libraries: must name at least one library")
    for tag, file in value.items():
        if tag not in TAGS:
            raise ValueError(f"$.libraries: unknown platform tag {_quote(tag)} (use {', '.join(TAGS)})")
        path = f'$.libraries["{tag}"]'
        what = f"must be a path 'META-INF/pyjvm/native/{tag}/<file>'"
        _string(file, path, what)
        prefix = f"META-INF/pyjvm/native/{tag}/"
        if not file.startswith(prefix) or not _LIBRARY_FILE.fullmatch(file[len(prefix):]):
            raise ValueError(f"{path}: {what}")


def _functions(value: Any, names: set[str]) -> None:
    if not isinstance(value, list):
        raise ValueError("$.functions: must be a JSON array")
    for i, item in enumerate(value):
        at = f"$.functions[{i}]"
        f = _object(item, at, _FUNCTION_KEYS)
        name = _string(f["name"], f"{at}.name", "must be an identifier")
        if not _NAME.fullmatch(name):
            raise ValueError(f"{at}.name: must be an identifier")
        if name in names:
            raise ValueError(f"{at}.name: duplicate name {_quote(name)}")
        names.add(name)
        sig_text = _string(f["signature"], f"{at}.signature", "must be a string")
        try:
            sig = parse_signature(sig_text)
        except SignatureError as exc:
            raise ValueError(f"{at}.signature: bad signature: {exc}") from None
        _doc(f["doc"], f"{at}.doc")
        path = f["path"]
        if path not in ("direct", "handle") or not isinstance(path, str):
            raise ValueError(f"{at}.path: must be 'direct' or 'handle'")
        uses_obj = any(p.type.scalar == "obj" for p in sig.params) or (sig.ret is not None and sig.ret.scalar == "obj")
        if path == "direct" and uses_obj:
            raise ValueError(f"{at}.signature: a 'direct' function cannot use the type obj")


def _exceptions(value: Any, names: set[str]) -> None:
    if not isinstance(value, list):
        raise ValueError("$.exceptions: must be a JSON array")
    for i, item in enumerate(value):
        at = f"$.exceptions[{i}]"
        x = _object(item, at, _EXCEPTION_KEYS)
        name = _string(x["name"], f"{at}.name", "must be an identifier")
        if not _NAME.fullmatch(name):
            raise ValueError(f"{at}.name: must be an identifier")
        if name in names:
            raise ValueError(f"{at}.name: duplicate name {_quote(name)}")
        names.add(name)
        rule = "must be one of " + ", ".join(BASES)
        if _string(x["base"], f"{at}.base", rule) not in BASES:
            raise ValueError(f"{at}.base: {rule}")
        _doc(x["doc"], f"{at}.doc")


def dump(obj: Any) -> str:
    """The canonical text of a valid descriptor: sorted keys, two-space indent, ASCII only, a trailing newline.
    ``validate`` runs first, so an invalid descriptor is never written."""
    validate(obj)
    return json.dumps(obj, sort_keys=True, indent=2) + "\n"
