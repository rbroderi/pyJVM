# SPDX-License-Identifier: GPL-3.0-or-later
"""Read an extension library's own table (design D3, D5): the part of its descriptor the library defines.

``extract(lib, module)`` loads the library in a **child** interpreter (``timeout=60``), never in the calling process: a
library's init runs native code, and a build tool must survive a broken one. The child calls the init symbol with a
null API pointer (D5: an init must allow that), reads the ``PjModuleDef`` with bounded string reads and prints it as
JSON. The result is ``{"abi", "version", "doc", "functions", "exceptions"}`` in the descriptor's own form (D3).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

TIMEOUT = 60
_HERE = Path(__file__).resolve().parent

# Runs in the child: argv is [the directory of this file, library, module]; abi.py and descriptor.py (stdlib only)
# are loaded from there, not the whole pyjvm315 package. Prints one JSON object, or a message on stderr and exits 1.
_CHILD = r'''
import ctypes, importlib.util, json, os, sys

def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(sys.argv[1], name + ".py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m

abi = load("abi")
BASES = load("descriptor").BASES

MAX_STRING = 1 << 20
MAX_ENTRIES = 1 << 16

def fail(text):
    sys.stderr.write(text + "\n")
    sys.exit(1)

def string(address, what, nullable):
    if not address:
        if nullable:
            return None
        fail(what + " is null")
    out = bytearray()
    while True:
        b = ctypes.c_ubyte.from_address(address + len(out)).value
        if b == 0:
            break
        out.append(b)
        if len(out) > MAX_STRING:
            fail(what + " is longer than %d bytes" % MAX_STRING)
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        fail(what + " is not UTF-8")

lib_path, module = sys.argv[2], sys.argv[3]
try:
    lib = ctypes.CDLL(lib_path)
except OSError as e:
    fail("cannot load %s (%s)" % (lib_path, e))
symbol = abi.init_symbol(module)
try:
    init = getattr(lib, symbol)
except AttributeError:
    fail("%s does not export %s" % (lib_path, symbol))
init.restype = ctypes.c_void_p
init.argtypes = [ctypes.c_void_p]
address = init(None)
if not address:
    fail("%s returned no table when given a null API" % symbol)
d = abi.PjModuleDef.from_address(address)
if d.abi_major != abi.ABI_MAJOR or d.abi_minor > abi.ABI_MINOR:
    fail("its table is for ABI %d.%d; this build tool knows %d.%d" % (d.abi_major, d.abi_minor, abi.ABI_MAJOR, abi.ABI_MINOR))
name = string(d.name, "the module name", False)
if name != module:
    fail("its module is named %r, not %r" % (name, module))
if d.n_functions > MAX_ENTRIES or d.n_exceptions > MAX_ENTRIES:
    fail("its table lists too many entries")
if d.n_functions and not d.functions or d.n_exceptions and not d.exceptions:
    fail("its table has a null array")
if not d.free_buf:
    fail("its free_buf is null")
functions = []
for i in range(d.n_functions):
    f = abi.PjFunctionDef.from_address(d.functions + i * ctypes.sizeof(abi.PjFunctionDef))
    fname = string(f.name, "function %d name" % i, False)
    if f.flags & ~abi.FLAG_HANDLE_PATH:
        fail("function %s has unknown flags 0x%x" % (fname, f.flags))
    if not f.ptr:
        fail("function %s has a null pointer" % fname)
    functions.append({"name": fname, "signature": string(f.signature, "function %s signature" % fname, False),
                      "doc": string(f.doc, "function %s doc" % fname, True),
                      "path": "handle" if f.flags & abi.FLAG_HANDLE_PATH else "direct"})
exceptions = []
for i in range(d.n_exceptions):
    x = abi.PjExceptionDef.from_address(d.exceptions + i * ctypes.sizeof(abi.PjExceptionDef))
    ename = string(x.name, "exception %d name" % i, False)
    if not 1 <= x.base <= len(BASES):
        fail("exception %s has unknown base kind %d" % (ename, x.base))
    if not x.id_slot:
        fail("exception %s has a null id_slot" % ename)
    exceptions.append({"name": ename, "base": BASES[x.base - 1], "doc": string(x.doc, "exception %s doc" % ename, True)})
json.dump({"abi": "%d.%d" % (d.abi_major, d.abi_minor), "version": string(d.version, "the module version", False),
           "doc": string(d.doc, "the module doc", True), "functions": functions, "exceptions": exceptions}, sys.stdout)
'''


class ExtractError(RuntimeError):
    """The library's table could not be read; the message says why (the child's own text)."""


def extract(lib: Path, module: str) -> dict[str, Any]:
    """The table of the extension library ``lib`` for ``module``, read in a child interpreter."""
    lib = Path(lib).resolve()
    cmd = [sys.executable, "-I", "-c", _CHILD, str(_HERE), str(lib), module]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ExtractError(f"extension library {lib}: reading its table took longer than {TIMEOUT} s") from None
    if proc.returncode != 0:
        text = proc.stderr.strip() or f"the reader exited with status {proc.returncode}"
        raise ExtractError(f"extension library {lib}: {text}")
    try:
        return json.loads(proc.stdout)
    except ValueError:
        raise ExtractError(f"extension library {lib}: the reader printed no table") from None
