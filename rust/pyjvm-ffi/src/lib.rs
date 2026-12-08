// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! `pyjvm_ffi`: the native helper behind pyJVM's `_ctypes` (plan `work/n6_ctypes_plan.md` 1.3).
//!
//! A thin C ABI over libffi (linked in statically from the vendored `libffi-sys`) plus the thread-local copies of
//! `errno` and the Windows last error that ctypes' `use_errno` / `use_last_error` need. The runtime reaches every
//! function through the Java FFM API; nothing else is exported (no `ffi_*` symbol).
//!
//! Rules kept by every function here: no Rust code on a call path can panic (no indexing, no `unwrap`; the release
//! profile has `panic = "abort"` and an `extern "C"` function aborts on a panic in any case, so nothing unwinds into
//! C or Java), and the only dependency is `libffi-sys`: the C library is declared by hand.
#![allow(clippy::missing_safety_doc)]

use core::ffi::c_void;
use core::mem::{align_of, size_of};
use core::ptr::{addr_of_mut, null_mut};
use libffi_sys::{
    ffi_abi_FFI_DEFAULT_ABI, ffi_call, ffi_cif, ffi_closure, ffi_closure_alloc, ffi_closure_free, ffi_prep_cif,
    ffi_prep_cif_var, ffi_prep_closure_loc, ffi_status_FFI_BAD_ARGTYPE, ffi_status_FFI_OK, ffi_type,
    ffi_type_double, ffi_type_float, ffi_type_longdouble, ffi_type_pointer, ffi_type_sint16, ffi_type_sint32,
    ffi_type_sint64, ffi_type_sint8, ffi_type_uint16, ffi_type_uint32, ffi_type_uint64, ffi_type_uint8,
    ffi_type_void, FFI_TYPE_STRUCT,
};
use std::cell::Cell;

#[cfg(test)]
mod tests;

/// The ABI of this helper; `CtypesNative` refuses any other value.
const ABI: u32 = 1;

/// Flag bit 0 of `pyjvm_ffi_call` and of a closure: swap `errno` with the thread's private copy.
const USE_ERRNO: u32 = 1;
/// Flag bit 1: the same for the Windows last error (ignored on other systems).
const USE_LASTERROR: u32 = 2;

/// `*status` of `pyjvm_ffi_cif_new` when the cif itself could not be allocated (not an `ffi_status`).
const STATUS_NO_MEMORY: i32 = -1;

thread_local! {
    // const-initialised: no lazy allocation, so a thread the JVM never saw (a C thread calling a closure) can use them.
    static ERRNO: Cell<i32> = const { Cell::new(0) };
    static LASTERR: Cell<u32> = const { Cell::new(0) };
}

extern "C" {
    #[cfg(windows)]
    fn _errno() -> *mut i32;
    #[cfg(all(unix, not(target_os = "macos")))]
    fn __errno_location() -> *mut i32;
    #[cfg(target_os = "macos")]
    fn __error() -> *mut i32;
    fn malloc(n: usize) -> *mut c_void;
    fn calloc(n: usize, m: usize) -> *mut c_void;
    fn free(p: *mut c_void);
}

// `memmove` / `memset` are only used as addresses. On Windows they are declared through the CRT's import library, so
// that the address is the function in VCRUNTIME140.dll (what CPython's `_memmove_addr` is), not a jump stub here.
#[cfg(windows)]
#[link(name = "vcruntime")]
extern "C" {
    fn memmove(d: *mut c_void, s: *const c_void, n: usize) -> *mut c_void;
    fn memset(d: *mut c_void, c: i32, n: usize) -> *mut c_void;
}

#[cfg(not(windows))]
extern "C" {
    fn memmove(d: *mut c_void, s: *const c_void, n: usize) -> *mut c_void;
    fn memset(d: *mut c_void, c: i32, n: usize) -> *mut c_void;
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn GetLastError() -> u32;
    fn SetLastError(v: u32);
}

/// The calling thread's real `errno` cell (the C runtime's own).
#[inline(always)]
unsafe fn errno_ptr() -> *mut i32 {
    #[cfg(windows)]
    {
        _errno()
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        __errno_location()
    }
    #[cfg(target_os = "macos")]
    {
        __error()
    }
}

/// The flags this system honours: bit 1 only on Windows.
#[inline(always)]
fn effective(flags: u32) -> u32 {
    if cfg!(windows) {
        flags & (USE_ERRNO | USE_LASTERROR)
    } else {
        flags & USE_ERRNO
    }
}

/// Swaps the real `errno` / last error with the calling thread's private copies, by `flags` (exactly the swap of
/// CPython's `_ctypes_callproc` in `callproc.c` and of `_CallPythonObject` in `callbacks.c`). On Windows the real last
/// error is read before anything else runs and written back last, so reaching `errno` cannot disturb it.
#[inline(always)]
unsafe fn swap(flags: u32) {
    #[cfg(windows)]
    let real_le = GetLastError();
    if flags & USE_ERRNO != 0 {
        let p = errno_ptr();
        if !p.is_null() {
            let real = *p;
            *p = ERRNO.with(|c| c.replace(real));
        }
    }
    #[cfg(windows)]
    {
        if flags & USE_LASTERROR != 0 {
            SetLastError(LASTERR.with(|c| c.replace(real_le)));
        } else {
            SetLastError(real_le);
        }
    }
}

/// Rounds `n` up to a multiple of the pointer alignment, or None on overflow.
#[inline(always)]
fn round_up_ptr(n: usize) -> Option<usize> {
    let a = align_of::<*mut c_void>();
    n.checked_add(a - 1).map(|v| v / a * a)
}

/// Bytes for a header of `head` bytes (rounded up to pointer alignment) followed by `n + 1` pointers, or None on
/// overflow.
#[inline(always)]
fn block_size(head: usize, n: usize) -> Option<usize> {
    let tail = n.checked_add(1)?.checked_mul(size_of::<*mut ffi_type>())?;
    round_up_ptr(head)?.checked_add(tail)
}

/// The helper's ABI version: 1.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_abi() -> u32 {
    ABI
}

/// libffi's built-in descriptor for `code`: 0 void, 1 uint8, 2 sint8, 3 uint16, 4 sint16, 5 uint32, 6 sint32,
/// 7 uint64, 8 sint64, 9 float, 10 double, 11 pointer, 12 longdouble; NULL for anything else.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_type(code: u32) -> *mut ffi_type {
    // Only the addresses of libffi's static descriptors are taken (safe for a `static mut`); nothing is read.
    match code {
        0 => addr_of_mut!(ffi_type_void),
        1 => addr_of_mut!(ffi_type_uint8),
        2 => addr_of_mut!(ffi_type_sint8),
        3 => addr_of_mut!(ffi_type_uint16),
        4 => addr_of_mut!(ffi_type_sint16),
        5 => addr_of_mut!(ffi_type_uint32),
        6 => addr_of_mut!(ffi_type_sint32),
        7 => addr_of_mut!(ffi_type_uint64),
        8 => addr_of_mut!(ffi_type_sint64),
        9 => addr_of_mut!(ffi_type_float),
        10 => addr_of_mut!(ffi_type_double),
        11 => addr_of_mut!(ffi_type_pointer),
        12 => addr_of_mut!(ffi_type_longdouble),
        _ => null_mut(),
    }
}

/// A `malloc`ed `FFI_TYPE_STRUCT` descriptor with its own NULL-terminated copy of the `n` pointers at `elements`.
/// `size` and `alignment` are stored as given (libffi then does not lay the structure out again; CPython does the
/// same in `stgdict.c`). NULL when out of memory. Free it with `pyjvm_ffi_struct_type_free`, and only after every cif
/// that refers to it is gone.
///
/// # Safety
/// `elements` points to `n` valid descriptors (it may be NULL only when `n` is 0).
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_struct_type(
    size: usize,
    alignment: u16,
    elements: *const *mut ffi_type,
    n: usize,
) -> *mut ffi_type {
    let (head, total) = match (round_up_ptr(size_of::<ffi_type>()), block_size(size_of::<ffi_type>(), n)) {
        (Some(h), Some(t)) => (h, t),
        _ => return null_mut(),
    };
    let block = malloc(total) as *mut u8;
    if block.is_null() {
        return null_mut();
    }
    let t = block as *mut ffi_type;
    let elems = block.add(head) as *mut *mut ffi_type;
    for i in 0..n {
        *elems.add(i) = *elements.add(i);
    }
    *elems.add(n) = null_mut();
    t.write(ffi_type { size, alignment, type_: FFI_TYPE_STRUCT, elements: elems });
    t
}

/// Frees a descriptor made by `pyjvm_ffi_struct_type` (NULL is ignored).
///
/// # Safety
/// `t` came from `pyjvm_ffi_struct_type`, is freed once, and no live cif refers to it.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_struct_type_free(t: *mut ffi_type) {
    free(t as *mut c_void);
}

/// A `malloc`ed cif with its own copy of the `nargs` argument descriptors, for `FFI_DEFAULT_ABI`. `nfixed < 0`:
/// `ffi_prep_cif`; otherwise `ffi_prep_cif_var(nfixed, nargs)` (CPython's rule: a variadic call passes more arguments
/// than `argtypes` has). On failure: NULL, and `*status` is the `ffi_status` (`FFI_BAD_ARGTYPE` also when
/// `nfixed > nargs`, which libffi only asserts), or -1 when out of memory. On success `*status` is 0.
///
/// # Safety
/// `rtype` and the `nargs` pointers at `atypes` are valid descriptors that outlive the cif (`atypes` may be NULL only
/// when `nargs` is 0); `status` is NULL or writable.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_cif_new(
    rtype: *mut ffi_type,
    atypes: *const *mut ffi_type,
    nargs: u32,
    nfixed: i32,
    status: *mut i32,
) -> *mut ffi_cif {
    let report = |v: i32| {
        if !status.is_null() {
            *status = v;
        }
    };
    if nfixed >= 0 && nfixed as u32 > nargs {
        report(ffi_status_FFI_BAD_ARGTYPE as i32);
        return null_mut();
    }
    let (head, total) = match (round_up_ptr(size_of::<ffi_cif>()), block_size(size_of::<ffi_cif>(), nargs as usize)) {
        (Some(h), Some(t)) => (h, t),
        _ => {
            report(STATUS_NO_MEMORY);
            return null_mut();
        }
    };
    let block = calloc(1, total) as *mut u8;
    if block.is_null() {
        report(STATUS_NO_MEMORY);
        return null_mut();
    }
    let cif = block as *mut ffi_cif;
    let arr = block.add(head) as *mut *mut ffi_type;
    for i in 0..nargs as usize {
        *arr.add(i) = *atypes.add(i);
    }
    let st = if nfixed < 0 {
        ffi_prep_cif(cif, ffi_abi_FFI_DEFAULT_ABI, nargs, rtype, arr)
    } else {
        ffi_prep_cif_var(cif, ffi_abi_FFI_DEFAULT_ABI, nfixed as u32, nargs, rtype, arr)
    };
    if st != ffi_status_FFI_OK {
        free(block as *mut c_void);
        report(st as i32);
        return null_mut();
    }
    report(0);
    cif
}

/// Frees a cif made by `pyjvm_ffi_cif_new` (NULL is ignored).
///
/// # Safety
/// `cif` came from `pyjvm_ffi_cif_new`, is freed once, and no closure or call uses it any more.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_cif_free(cif: *mut ffi_cif) {
    free(cif as *mut c_void);
}

/// Calls `f` through `cif` (`ffi_call`). Flag bit 0 swaps `errno` with the thread's private copy right before the call
/// and again right after; bit 1 does the same for `GetLastError` / `SetLastError` on Windows and is ignored elsewhere.
///
/// # Safety
/// `cif` is a live cif matching `f`'s real prototype; `avalues` holds `nargs` pointers to argument values of the cif's
/// types; `rvalue` is writable for at least `max(rtype.size, 8)` bytes (libffi widens small integer results to
/// `ffi_arg`).
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_call(
    cif: *mut ffi_cif,
    f: *const c_void,
    rvalue: *mut c_void,
    avalues: *mut *mut c_void,
    flags: u32,
) {
    // NULL becomes None (libffi then faults, as calling NULL would); never an invalid fn pointer value.
    let func = core::mem::transmute::<*const c_void, Option<unsafe extern "C" fn()>>(f);
    let flags = effective(flags);
    if flags != 0 {
        swap(flags);
    }
    ffi_call(cif, func, rvalue, avalues);
    if flags != 0 {
        swap(flags);
    }
}

/// The calling thread's private `errno` copy.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_errno_get() -> i32 {
    ERRNO.with(|c| c.get())
}

/// Sets the calling thread's private `errno` copy; returns the old value.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_errno_set(v: i32) -> i32 {
    ERRNO.with(|c| c.replace(v))
}

/// The calling thread's private last-error copy (on systems other than Windows nothing else reads it).
#[no_mangle]
pub extern "C" fn pyjvm_ffi_lasterror_get() -> u32 {
    LASTERR.with(|c| c.get())
}

/// Sets the calling thread's private last-error copy; returns the old value.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_lasterror_set(v: u32) -> u32 {
    LASTERR.with(|c| c.replace(v))
}

/// The upcall a closure forwards to: `(cif, ret, args, id)`, the runtime's single FFM upcall stub.
pub type Upcall = unsafe extern "C" fn(*mut ffi_cif, *mut c_void, *mut *mut c_void, u64);

/// What the trampoline needs, kept in the closure's `user_data`.
#[repr(C)]
struct Rec {
    upcall: Upcall,
    id: u64,
    flags: u32,
}

/// libffi's closure function: the `errno` / last-error swap of `callbacks.c` on entry and on exit (by the closure's
/// flags) around the upcall.
unsafe extern "C" fn trampoline(cif: *mut ffi_cif, ret: *mut c_void, args: *mut *mut c_void, user: *mut c_void) {
    let rec = user as *const Rec;
    let flags = effective((*rec).flags);
    if flags != 0 {
        swap(flags);
    }
    ((*rec).upcall)(cif, ret, args, (*rec).id);
    if flags != 0 {
        swap(flags);
    }
}

/// A closure for `cif` (`ffi_closure_alloc` + `ffi_prep_closure_loc`) whose calls go to `upcall(cif, ret, args, id)`
/// through the trampoline, which swaps `errno` / the last error by `flags` as `pyjvm_ffi_call` does. `*code` receives
/// the address C calls. Returns the closure handle for `pyjvm_ffi_closure_free`, or NULL on failure (`upcall` or
/// `code` NULL, out of memory, or libffi refusing the cif); `*code` is untouched then.
///
/// # Safety
/// `cif` is a live cif that outlives the closure; `code` is writable.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_closure_new(
    cif: *mut ffi_cif,
    upcall: Option<Upcall>,
    id: u64,
    flags: u32,
    code: *mut *mut c_void,
) -> *mut c_void {
    let upcall = match upcall {
        Some(u) => u,
        None => return null_mut(),
    };
    if code.is_null() {
        return null_mut();
    }
    let rec = malloc(size_of::<Rec>()) as *mut Rec;
    if rec.is_null() {
        return null_mut();
    }
    rec.write(Rec { upcall, id, flags });
    let mut exec: *mut c_void = null_mut();
    let closure = ffi_closure_alloc(size_of::<ffi_closure>(), &mut exec) as *mut ffi_closure;
    if closure.is_null() {
        free(rec as *mut c_void);
        return null_mut();
    }
    let st = ffi_prep_closure_loc(closure, cif, Some(trampoline), rec as *mut c_void, exec);
    if st != ffi_status_FFI_OK {
        ffi_closure_free(closure as *mut c_void);
        free(rec as *mut c_void);
        return null_mut();
    }
    *code = exec;
    closure as *mut c_void
}

/// Frees a closure made by `pyjvm_ffi_closure_new` and its trampoline record (NULL is ignored).
///
/// **Not guaranteed safe against a concurrent call:** nothing here stops `closure_free` from running while the
/// trampoline for the same closure is executing on another thread (or from a later call through a stale code
/// address); either would use freed memory. The caller must order it: the runtime frees a closure only when no C
/// code can still call it (plan 1.5; ticket 8 owns that ordering).
///
/// # Safety
/// `closure` came from `pyjvm_ffi_closure_new`, is freed once, and no thread is in or will enter its code.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_closure_free(closure: *mut c_void) {
    if closure.is_null() {
        return;
    }
    let rec = (*(closure as *mut ffi_closure)).user_data;
    ffi_closure_free(closure);
    free(rec);
}

/// `calloc(1, max(size, 1))`: zeroed memory; NULL only when out of memory.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_alloc(size: usize) -> *mut c_void {
    calloc(1, if size == 0 { 1 } else { size })
}

/// `free(p)`.
///
/// # Safety
/// `p` is NULL or came from `pyjvm_ffi_alloc` and is freed once.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ffi_free(p: *mut c_void) {
    free(p);
}

/// The C library's `memmove` as an address (ctypes' `_memmove_addr`).
#[no_mangle]
pub extern "C" fn pyjvm_ffi_memmove_addr() -> *const c_void {
    memmove as *const c_void
}

/// The C library's `memset` as an address (ctypes' `_memset_addr`).
#[no_mangle]
pub extern "C" fn pyjvm_ffi_memset_addr() -> *const c_void {
    memset as *const c_void
}
