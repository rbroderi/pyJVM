# SPDX-License-Identifier: GPL-3.0-or-later
"""rust/pyjvm-ffi, the native helper of _ctypes (plan N6 ctypes 1.3, ticket 3), driven from the reference
interpreter's own ctypes: no JVM is started. The helper and the test library are built offline into a temporary
cache by tools/native_build.py. Needs cargo: skipped without it, unless PYJVM_REQUIRE_RUST=1 (then it fails)."""
import ctypes
import os
import shutil
import struct
import subprocess
import sys
from ctypes import CFUNCTYPE, POINTER, byref, c_int, c_int32, c_int64, c_size_t, c_uint16, c_uint32, c_uint64, c_void_p
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import native_build  # noqa: E402

# Plan 1.3 / 1.10 C2: exactly these names are exported (compared by name: the linker may fold the *_free functions).
EXPORTS = sorted([
    "pyjvm_ffi_abi", "pyjvm_ffi_type", "pyjvm_ffi_struct_type", "pyjvm_ffi_struct_type_free", "pyjvm_ffi_cif_new",
    "pyjvm_ffi_cif_free", "pyjvm_ffi_call", "pyjvm_ffi_errno_get", "pyjvm_ffi_errno_set", "pyjvm_ffi_lasterror_get",
    "pyjvm_ffi_lasterror_set", "pyjvm_ffi_closure_new", "pyjvm_ffi_closure_free", "pyjvm_ffi_alloc", "pyjvm_ffi_free",
    "pyjvm_ffi_memmove_addr", "pyjvm_ffi_memset_addr",
])
WINDOWS_IMPORTS = {"kernel32.dll", "ntdll.dll", "vcruntime140.dll", "api-ms-win-crt-runtime-l1-1-0.dll",
                   "api-ms-win-crt-heap-l1-1-0.dll"}
VOID, UINT8, SINT8, UINT16, SINT16, UINT32, SINT32, UINT64, SINT64, FLOAT, DOUBLE, POINTER_T, LONGDOUBLE = range(13)
LONG = SINT32 if sys.platform == "win32" else SINT64
USE_ERRNO = 1
ERANGE = 34
UPCALL = CFUNCTYPE(None, c_void_p, c_void_p, POINTER(c_void_p), c_uint64)


def _need_cargo():
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")


@pytest.fixture(scope="module")
def paths(tmp_path_factory):
    _need_cargo()
    cache = tmp_path_factory.mktemp("native-cache")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        yield native_build.build("pyjvm-ffi"), native_build.build("pyjvm-testlib")


def _prototypes(lib):
    f = lib
    f.pyjvm_ffi_abi.restype = c_uint32
    f.pyjvm_ffi_type.argtypes = [c_uint32]
    f.pyjvm_ffi_type.restype = c_void_p
    f.pyjvm_ffi_struct_type.argtypes = [c_size_t, c_uint16, POINTER(c_void_p), c_size_t]
    f.pyjvm_ffi_struct_type.restype = c_void_p
    f.pyjvm_ffi_struct_type_free.argtypes = [c_void_p]
    f.pyjvm_ffi_struct_type_free.restype = None
    f.pyjvm_ffi_cif_new.argtypes = [c_void_p, POINTER(c_void_p), c_uint32, c_int32, POINTER(c_int32)]
    f.pyjvm_ffi_cif_new.restype = c_void_p
    f.pyjvm_ffi_cif_free.argtypes = [c_void_p]
    f.pyjvm_ffi_cif_free.restype = None
    f.pyjvm_ffi_call.argtypes = [c_void_p, c_void_p, c_void_p, POINTER(c_void_p), c_uint32]
    f.pyjvm_ffi_call.restype = None
    f.pyjvm_ffi_errno_get.restype = c_int32
    f.pyjvm_ffi_errno_set.argtypes = [c_int32]
    f.pyjvm_ffi_errno_set.restype = c_int32
    f.pyjvm_ffi_lasterror_get.restype = c_uint32
    f.pyjvm_ffi_lasterror_set.argtypes = [c_uint32]
    f.pyjvm_ffi_lasterror_set.restype = c_uint32
    f.pyjvm_ffi_closure_new.argtypes = [c_void_p, c_void_p, c_uint64, c_uint32, POINTER(c_void_p)]
    f.pyjvm_ffi_closure_new.restype = c_void_p
    f.pyjvm_ffi_closure_free.argtypes = [c_void_p]
    f.pyjvm_ffi_closure_free.restype = None
    f.pyjvm_ffi_alloc.argtypes = [c_size_t]
    f.pyjvm_ffi_alloc.restype = c_void_p
    f.pyjvm_ffi_free.argtypes = [c_void_p]
    f.pyjvm_ffi_free.restype = None
    f.pyjvm_ffi_memmove_addr.restype = c_void_p
    f.pyjvm_ffi_memset_addr.restype = c_void_p
    return f


@pytest.fixture(scope="module")
def ffi(paths):
    return _prototypes(ctypes.CDLL(str(paths[0])))


@pytest.fixture(scope="module")
def testlib(paths):
    return ctypes.CDLL(str(paths[1]))


@pytest.fixture(scope="module")
def libc():
    return ctypes.CDLL("ucrtbase") if sys.platform == "win32" else ctypes.CDLL(None)


def _addr(fn) -> int:
    return ctypes.cast(fn, c_void_p).value


def _ptrs(values):
    return (c_void_p * max(len(values), 1))(*values)


def _cif(ffi, rtype, atypes, nfixed=-1):
    status = c_int32(99)
    cif = ffi.pyjvm_ffi_cif_new(rtype, _ptrs(atypes), len(atypes), nfixed, byref(status))
    assert cif and status.value == 0, status.value
    return cif


def _call(ffi, cif, fn, args, flags=0, size=16):
    """Calls through the helper; ``args`` are ctypes objects holding the argument values. Returns the result bytes."""
    ret = ctypes.create_string_buffer(max(size, 8))
    ffi.pyjvm_ffi_call(cif, fn, ret, _ptrs([ctypes.addressof(a) for a in args]), flags)
    return ret.raw


def _t(ffi, code):
    return ffi.pyjvm_ffi_type(code)


# --- the export and import tables ---------------------------------------------------------------------------------

def _pe_tables(path: Path) -> tuple[list[str], list[str]]:
    """(exported names, imported DLL names) of a PE32+ file."""
    data = path.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe:pe + 4] == b"PE\0\0"
    nsec, opt_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    assert struct.unpack_from("<H", data, opt)[0] == 0x20B  # PE32+
    exp_rva, imp_rva = struct.unpack_from("<I", data, opt + 112)[0], struct.unpack_from("<I", data, opt + 120)[0]
    sections = [struct.unpack_from("<IIII", data, opt + opt_size + 40 * i + 8) for i in range(nsec)]

    def off(rva):
        for vsize, vaddr, rawsize, rawptr in sections:
            if vaddr <= rva < vaddr + max(vsize, rawsize):
                return rva - vaddr + rawptr
        raise AssertionError(f"RVA {rva:#x} is in no section")

    def cstr(rva):
        start = off(rva)
        return data[start:data.index(b"\0", start)].decode("ascii")

    exports = []
    if exp_rva:
        count, names = struct.unpack_from("<I", data, off(exp_rva) + 24)[0], struct.unpack_from("<I", data, off(exp_rva) + 32)[0]
        exports = [cstr(struct.unpack_from("<I", data, off(names) + 4 * i)[0]) for i in range(count)]
    imports = []
    desc = off(imp_rva) if imp_rva else None
    while desc is not None:
        fields = struct.unpack_from("<IIIII", data, desc)
        if not any(fields):
            break
        imports.append(cstr(fields[3]))
        desc += 20
    return exports, imports


def _nm(path: Path, *flags: str) -> list[str]:
    nm = shutil.which("nm")
    if nm is None:
        pytest.fail("nm is needed to read the helper's dynamic symbol table")
    r = subprocess.run([nm, "-D", *flags, str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return [line.split()[-1] for line in r.stdout.splitlines() if line.strip()]


def test_exports_are_exactly_the_helper_functions(paths):
    lib = paths[0]
    if sys.platform == "win32":
        exports, _ = _pe_tables(lib)
    else:
        exports = _nm(lib, "--defined-only")
        assert not [n for n in _nm(lib, "--undefined-only") if n.startswith("ffi_")]
    assert sorted(exports) == EXPORTS


@pytest.mark.skipif(sys.platform != "win32", reason="PE import table: Windows only")
def test_windows_imports_are_the_expected_dlls(paths):
    _, imports = _pe_tables(paths[0])
    assert {name.lower() for name in imports} == WINDOWS_IMPORTS


# --- calls -------------------------------------------------------------------------------------------------------

def test_abi_and_type_descriptors(ffi):
    assert ffi.pyjvm_ffi_abi() == 1
    addresses = [_t(ffi, code) for code in range(13)]
    assert all(addresses) and len(set(addresses)) == 13
    assert ffi.pyjvm_ffi_type(13) is None


def test_calls_into_the_c_library(ffi, libc):
    cif = _cif(ffi, _t(ffi, SINT32), [_t(ffi, SINT32)])
    assert struct.unpack_from("<i", _call(ffi, cif, _addr(libc.abs), [c_int(-42)]))[0] == 42
    ffi.pyjvm_ffi_cif_free(cif)
    text = ctypes.create_string_buffer(b"hello, world")
    cif = _cif(ffi, _t(ffi, UINT64), [_t(ffi, POINTER_T)])
    assert struct.unpack_from("<Q", _call(ffi, cif, _addr(libc.strlen), [c_void_p(ctypes.addressof(text))]))[0] == 12
    ffi.pyjvm_ffi_cif_free(cif)


def test_strtol_with_the_errno_flag(ffi, libc):
    if sys.platform == "win32":
        libc._errno.restype = POINTER(c_int)
        real = libc._errno()
    else:
        libc.__errno_location.restype = POINTER(c_int)
        real = libc.__errno_location()
    big = ctypes.create_string_buffer(b"99999999999999999999999")
    cif = _cif(ffi, _t(ffi, LONG), [_t(ffi, POINTER_T), _t(ffi, POINTER_T), _t(ffi, SINT32)])
    reference_private = ctypes.get_errno()
    ffi.pyjvm_ffi_errno_set(0)
    real[0] = 7
    out = _call(ffi, cif, _addr(libc.strtol), [c_void_p(ctypes.addressof(big)), c_void_p(), c_int(10)], USE_ERRNO)
    after = real[0]
    long_max = 2**31 - 1 if LONG == SINT32 else 2**63 - 1
    assert struct.unpack_from("<i" if LONG == SINT32 else "<q", out)[0] == long_max
    assert ffi.pyjvm_ffi_errno_get() == ERANGE      # the callee's errno went to the helper's private copy
    assert after == 7                                # the real errno is what it was before the call
    assert ctypes.get_errno() == reference_private   # the reference interpreter's own copy is untouched
    ffi.pyjvm_ffi_cif_free(cif)


def test_structure_descriptors_with_the_test_library(ffi, testlib):
    s32, s64, dbl = _t(ffi, SINT32), _t(ffi, SINT64), _t(ffi, DOUBLE)
    div_t = ffi.pyjvm_ffi_struct_type(8, 4, _ptrs([s32, s32]), 2)
    big_t = ffi.pyjvm_ffi_struct_type(24, 8, _ptrs([s64, s64, s64]), 3)
    dd_t = ffi.pyjvm_ffi_struct_type(16, 8, _ptrs([dbl, dbl]), 2)
    assert div_t and big_t and dd_t
    size, align, kind = struct.unpack_from("<QHH", ctypes.string_at(div_t, 12))
    assert (size, align, kind) == (8, 4, 13)        # FFI_TYPE_STRUCT, size and alignment as given
    cif = _cif(ffi, div_t, [s32, s32])
    assert struct.unpack_from("<ii", _call(ffi, cif, _addr(testlib.pyjvm_testlib_div), [c_int(-7), c_int(2)])) == (-3, -1)
    ffi.pyjvm_ffi_cif_free(cif)
    cif = _cif(ffi, big_t, [])
    assert struct.unpack_from("<qqq", _call(ffi, cif, _addr(testlib.pyjvm_testlib_big), [], size=24)) == (1, -2, 3)
    ffi.pyjvm_ffi_cif_free(cif)
    cif = _cif(ffi, dbl, [dd_t])
    arg = (ctypes.c_double * 2)(1.5, 0.25)
    assert struct.unpack_from("<d", _call(ffi, cif, _addr(testlib.pyjvm_testlib_dd), [arg]))[0] == 15.25
    ffi.pyjvm_ffi_cif_free(cif)
    for t in (div_t, big_t, dd_t):
        ffi.pyjvm_ffi_struct_type_free(t)


def _closure(ffi, cif, upcall, ident):
    code = c_void_p()
    handle = ffi.pyjvm_ffi_closure_new(cif, _addr(upcall), ident, 0, byref(code))
    assert handle and code.value
    return handle, code.value


def test_closure_with_a_reference_ctypes_upcall_through_qsort(ffi, libc):
    seen = []

    def compare(cif, ret, args, ident):
        a = c_int.from_address(ctypes.cast(args[0], POINTER(c_void_p))[0]).value
        b = c_int.from_address(ctypes.cast(args[1], POINTER(c_void_p))[0]).value
        seen.append(ident)
        c_int64.from_address(ret).value = (a > b) - (a < b)   # a full ffi_arg, as the runtime's stub writes it

    upcall = UPCALL(compare)
    cif = _cif(ffi, _t(ffi, SINT32), [_t(ffi, POINTER_T), _t(ffi, POINTER_T)])
    handle, code = _closure(ffi, cif, upcall, 77)
    values = (c_int * 8)(5, -3, 99, 0, 7, 7, -100, 42)
    libc.qsort.argtypes = [c_void_p, c_size_t, c_size_t, c_void_p]
    libc.qsort.restype = None
    libc.qsort(values, 8, ctypes.sizeof(c_int), code)
    assert list(values) == [-100, -3, 0, 5, 7, 7, 42, 99]
    assert seen and set(seen) == {77}
    ffi.pyjvm_ffi_closure_free(handle)
    ffi.pyjvm_ffi_cif_free(cif)


def test_closure_called_on_a_foreign_thread(ffi, testlib):
    def twice_plus_one(cif, ret, args, ident):
        x = c_int64.from_address(args[0]).value
        c_int64.from_address(ret).value = 2 * x + ident

    upcall = UPCALL(twice_plus_one)
    cif = _cif(ffi, _t(ffi, SINT64), [_t(ffi, SINT64)])
    handle, code = _closure(ffi, cif, upcall, 1)
    testlib.pyjvm_testlib_call_on_thread.argtypes = [c_void_p, c_int64]
    testlib.pyjvm_testlib_call_on_thread.restype = c_int64
    assert testlib.pyjvm_testlib_call_on_thread(code, 20) == 41
    ffi.pyjvm_ffi_closure_free(handle)
    ffi.pyjvm_ffi_cif_free(cif)


def test_alloc_and_free(ffi):
    p = ffi.pyjvm_ffi_alloc(64)
    assert p and ctypes.string_at(p, 64) == bytes(64)
    z = ffi.pyjvm_ffi_alloc(0)
    assert z
    ffi.pyjvm_ffi_free(p)
    ffi.pyjvm_ffi_free(z)
    ffi.pyjvm_ffi_free(None)


def test_memmove_and_memset_are_the_c_library_functions(ffi):
    import _ctypes
    assert ffi.pyjvm_ffi_memmove_addr() == _ctypes._memmove_addr
    assert ffi.pyjvm_ffi_memset_addr() == _ctypes._memset_addr
