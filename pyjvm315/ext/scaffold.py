# SPDX-License-Identifier: GPL-3.0-or-later
"""``pyjvm-ext new <name>``: the files of a new extension project (R3-01, design D2 and D9 of ``work/q2_plan.md``).

``src/lib.rs`` uses only what the ``pyjvm-macros`` of pyJVM 0.1 accept: concrete parameter types, ``&str`` with no named
lifetime, the module function's ``&Bound<'_, PyModule>``. A test checks that the scaffold builds.
"""
from __future__ import annotations

import keyword
import re
import sys
from pathlib import Path

#: D2: a module name is letters, digits and ``_``, not starting with a digit (no dotted names).
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

#: Words a scaffold cannot use as a crate or module name: Rust keywords, and names the generated project already uses.
_RUST_KEYWORDS = frozenset("""
    as break const continue crate else enum extern false fn for if impl in let loop match mod move mut pub ref return self
    Self static struct super trait true type unsafe use where while async await dyn abstract become box do final macro
    override priv typeof unsized virtual yield try gen _
""".split())
_RESERVED = frozenset({"std", "core", "alloc", "test", "proc_macro", "pyjvm", "pyjvm_sys", "pyjvm_macros", "gcd",
                       "Bound", "PyModule", "PyResult"})


class ScaffoldError(ValueError):
    """The name or the target directory is not acceptable; the message is one line."""


def check_name(name: str) -> str:
    """``name`` when it can name an extension module and its crate, else a ``ScaffoldError``."""
    if not NAME.fullmatch(name) or name == "_":
        raise ScaffoldError(f"'{name}' is not a module name: use letters, digits and '_', not starting with a digit "
                            f"(no dotted names)")
    if keyword.iskeyword(name):
        raise ScaffoldError(f"'{name}' is a Python keyword and cannot be imported")
    if name in _RUST_KEYWORDS or name in _RESERVED:
        raise ScaffoldError(f"'{name}' cannot name the new crate (a Rust keyword, or a name the project already uses)")
    if name in sys.stdlib_module_names:
        raise ScaffoldError(f"'{name}' is the name of a standard library module; a built-in module wins over an extension")
    return name


def files(name: str) -> dict[str, str]:
    """Relative path (with ``/``) -> text of every file of the new project."""
    return {
        "Cargo.toml": f"""[package]
name = "{name}"
version = "0.1.0"
edition = "2021"
description = "A pyJVM extension module"
publish = false

[lib]
name = "{name}"
crate-type = ["cdylib"]

[dependencies]
pyjvm = "0.1"
""",
        "src/lib.rs": f"""use pyjvm::prelude::*;

/// Greatest common divisor of two integers.
#[pyfunction]
fn gcd(a: i64, b: i64) -> i64 {{
    if b == 0 {{ a.abs() }} else {{ gcd(b, a % b) }}
}}

#[pymodule]
fn {name}(m: &Bound<'_, PyModule>) -> PyResult<()> {{
    m.add_function(wrap_pyfunction!(gcd, m)?)?;
    Ok(())
}}
""",
        f"tests/test_{name}.py": f"""import {name}

print({name}.gcd(12, 18))
assert {name}.gcd(12, 18) == 6
""",
        "pyjvm-ext.toml": f"""[extension]
module = "{name}"
""",
        ".gitignore": "target/\n.pyjvm-ext/\ndist/\n",
    }


def create(name: str, parent: Path) -> Path:
    """Writes the project ``parent/name`` and returns its directory. A directory or file of that name is refused."""
    check_name(name)
    project = Path(parent) / name
    if project.exists():
        raise ScaffoldError(f"{project} already exists")
    for rel, text in files(name).items():
        target = project.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    return project
