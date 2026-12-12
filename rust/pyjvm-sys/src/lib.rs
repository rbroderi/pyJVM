// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The pyJVM extension ABI v0.1 (design D5 and D6 of `work/q2_plan.md`): the `#[repr(C)]` types, the function-pointer
//! table of the runtime (`PjApi`), the module table an extension returns (`PjModuleDef`), the exception kinds and the
//! other constants. This crate is the ABI's only definition; the runtime's `ExtAbi.java` builds its `MemoryLayout`s to
//! match it, and `pyjvm315/ext/abi.py` mirrors it with `ctypes`.
//!
//! Nothing here calls anything: the crate has no code, no dependencies and no `std`.
//!
//! The rules the types carry:
//! * One exported symbol per module: `pyjvm_ext_init_<module>(api: *const PjApi) -> *const PjModuleDef`
//!   ([`PjInitFn`]). It must work with a null `api` (the build tool calls it that way to read the table) and must not
//!   call the API then. A null result means initialisation failed (with an error set when `api` was not null).
//! * Handles ([`PjHandle`]) are 64-bit: 0 is "no object / an error is set". A local handle is valid until the extension
//!   call that received or created it returns; a global one (top bit set) until `global_drop`.
//! * Status results are 0 for success and -1 for "an error is set" (`is_true`: 1, 0 or -1).
//! * Buffers the runtime writes (`str_as_utf8`, `bytes_as`, `type_name`) have `cap` 0, belong to the runtime and stay
//!   valid until the current extension call returns; the extension never frees them.
//! * Buffers an extension returns on the direct path (design D6) are freed by the runtime through
//!   [`PjModuleDef::free_buf`] with `cap * size_of::<T>()` bytes and `align_of::<T>()`, unless `cap` is 0.
#![cfg_attr(not(test), no_std)]

use core::ffi::{c_char, c_void};

/// The ABI this crate describes: major 0, minor 1. The runtime loads major 0 with minor up to its own.
pub const ABI_MAJOR: u32 = 0;
/// See [`ABI_MAJOR`].
pub const ABI_MINOR: u32 = 1;

/// A reference to a Python object, owned by the runtime. 0 is "no object" (an error is set).
pub type PjHandle = u64;

/// [`PjFunctionDef::flags`] bit 0: the function uses the handle path ([`PjHandleFn`]); clear means the direct path.
/// No other bit is defined in ABI 0.1; the runtime refuses a table that sets one.
pub const FLAG_HANDLE_PATH: u32 = 1;

/// The first id the runtime gives to a module's own exception classes (written through [`PjExceptionDef::id_slot`]).
pub const FIRST_MODULE_EXCEPTION_ID: u32 = 4096;

/// The built-in exception kinds of ABI 0.1, for `err_set`, `err_set_os` and [`PjExceptionDef::base`].
/// `UnicodeDecodeError` and `UnicodeEncodeError` have no kind (they need five arguments).
pub mod kind {
    pub const BASE_EXCEPTION: u32 = 1;
    pub const EXCEPTION: u32 = 2;
    pub const TYPE_ERROR: u32 = 3;
    pub const VALUE_ERROR: u32 = 4;
    pub const OVERFLOW_ERROR: u32 = 5;
    pub const ZERO_DIVISION_ERROR: u32 = 6;
    pub const ARITHMETIC_ERROR: u32 = 7;
    pub const RUNTIME_ERROR: u32 = 8;
    pub const NOT_IMPLEMENTED_ERROR: u32 = 9;
    pub const KEY_ERROR: u32 = 10;
    pub const INDEX_ERROR: u32 = 11;
    pub const LOOKUP_ERROR: u32 = 12;
    pub const ATTRIBUTE_ERROR: u32 = 13;
    pub const NAME_ERROR: u32 = 14;
    pub const ASSERTION_ERROR: u32 = 15;
    pub const BUFFER_ERROR: u32 = 16;
    pub const EOF_ERROR: u32 = 17;
    pub const IMPORT_ERROR: u32 = 18;
    pub const MEMORY_ERROR: u32 = 19;
    pub const STOP_ITERATION: u32 = 20;
    pub const OS_ERROR: u32 = 21;
    pub const FILE_NOT_FOUND_ERROR: u32 = 22;
    pub const FILE_EXISTS_ERROR: u32 = 23;
    pub const PERMISSION_ERROR: u32 = 24;
    pub const TIMEOUT_ERROR: u32 = 25;
    pub const INTERRUPTED_ERROR: u32 = 26;
    pub const IS_A_DIRECTORY_ERROR: u32 = 27;
    pub const NOT_A_DIRECTORY_ERROR: u32 = 28;
    pub const BROKEN_PIPE_ERROR: u32 = 29;
    pub const CONNECTION_ERROR: u32 = 30;
    pub const SYSTEM_ERROR: u32 = 31;
    /// The highest built-in kind.
    pub const LAST: u32 = SYSTEM_ERROR;
}

/// A buffer: `len` and `cap` count elements (bytes for `str` and `bytes`).
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PjBuf {
    pub ptr: *mut u8,
    pub len: usize,
    pub cap: usize,
}

/// One function of a module. `name`, `signature` (design D4) and `doc` are NUL-terminated UTF-8; `doc` may be null.
/// `ptr` is a [`PjHandleFn`] when `flags & FLAG_HANDLE_PATH` is set, else a direct-path function (design D6).
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PjFunctionDef {
    pub name: *const c_char,
    pub signature: *const c_char,
    pub doc: *const c_char,
    pub flags: u32,
    pub ptr: *const c_void,
}

/// One exception class the runtime creates at import: `base` is a [`kind`] (1 to 31); the runtime writes the class's
/// id (from [`FIRST_MODULE_EXCEPTION_ID`] up) through `id_slot`, which must not be null.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PjExceptionDef {
    pub name: *const c_char,
    pub base: u32,
    pub doc: *const c_char,
    pub id_slot: *mut u32,
}

/// `free_buf(ptr, cap_bytes, align)`: frees a buffer the extension returned (design D6).
pub type PjFreeBuf = unsafe extern "C" fn(ptr: *mut u8, cap_bytes: usize, align: usize);

/// The table `pyjvm_ext_init_<module>` returns. It must stay valid for the life of the process.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PjModuleDef {
    pub abi_major: u32,
    pub abi_minor: u32,
    pub name: *const c_char,
    pub doc: *const c_char,
    pub version: *const c_char,
    pub n_functions: usize,
    pub functions: *const PjFunctionDef,
    pub n_exceptions: usize,
    pub exceptions: *const PjExceptionDef,
    pub free_buf: PjFreeBuf,
}

/// The init symbol's type: `pyjvm_ext_init_<module>`.
pub type PjInitFn = unsafe extern "C" fn(api: *const PjApi) -> *const PjModuleDef;

/// A handle-path function (design D6): `args` are the bound parameters in signature order (defaults applied);
/// `*out` 0 with status 0 means `None`.
pub type PjHandleFn = unsafe extern "C" fn(args: *const PjHandle, nargs: usize, out: *mut PjHandle) -> i32;

/// The runtime's function table. `size` is the size of the struct the runtime provides (at least this one's);
/// entries are append-only: a later minor version adds fields at the end.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PjApi {
    pub size: usize,
    pub abi_major: u32,
    pub abi_minor: u32,
    /// Sets the pending error to a built-in kind (or a module exception id) with a UTF-8 message.
    pub err_set: unsafe extern "C" fn(kind: u32, msg: *const u8, len: usize),
    /// Sets the pending error to an `OSError` kind (21 to 30) built as `OSError(errno, msg)`.
    pub err_set_os: unsafe extern "C" fn(kind: u32, errno: i32, msg: *const u8, len: usize),
    /// Sets the pending error to an exception object (or class); -1 when it is neither.
    pub err_set_object: unsafe extern "C" fn(exc: PjHandle) -> i32,
    /// 1 when an error is pending, else 0.
    pub err_occurred: unsafe extern "C" fn() -> i32,
    /// The pending exception object, which is no longer pending; 0 when none is.
    pub err_fetch: unsafe extern "C" fn() -> PjHandle,
    pub err_clear: unsafe extern "C" fn(),
    pub handle_dup: unsafe extern "C" fn(h: PjHandle) -> PjHandle,
    pub handle_drop: unsafe extern "C" fn(h: PjHandle),
    pub global_new: unsafe extern "C" fn(h: PjHandle) -> PjHandle,
    pub global_drop: unsafe extern "C" fn(g: PjHandle),
    pub none: unsafe extern "C" fn() -> PjHandle,
    pub bool_new: unsafe extern "C" fn(v: u8) -> PjHandle,
    pub int_from_i64: unsafe extern "C" fn(v: i64) -> PjHandle,
    pub int_from_u64: unsafe extern "C" fn(v: u64) -> PjHandle,
    pub float_new: unsafe extern "C" fn(v: f64) -> PjHandle,
    pub str_new: unsafe extern "C" fn(ptr: *const u8, len: usize) -> PjHandle,
    pub bytes_new: unsafe extern "C" fn(ptr: *const u8, len: usize) -> PjHandle,
    pub int_as_i64: unsafe extern "C" fn(h: PjHandle, out: *mut i64) -> i32,
    pub int_as_u64: unsafe extern "C" fn(h: PjHandle, out: *mut u64) -> i32,
    pub float_as_f64: unsafe extern "C" fn(h: PjHandle, out: *mut f64) -> i32,
    pub is_true: unsafe extern "C" fn(h: PjHandle) -> i32,
    pub str_as_utf8: unsafe extern "C" fn(h: PjHandle, out: *mut PjBuf) -> i32,
    pub bytes_as: unsafe extern "C" fn(h: PjHandle, out: *mut PjBuf) -> i32,
    pub type_name: unsafe extern "C" fn(h: PjHandle, out: *mut PjBuf) -> i32,
    pub repr_of: unsafe extern "C" fn(h: PjHandle) -> PjHandle,
    pub str_of: unsafe extern "C" fn(h: PjHandle) -> PjHandle,
    pub getattr: unsafe extern "C" fn(h: PjHandle, name: *const u8, len: usize) -> PjHandle,
    pub setattr: unsafe extern "C" fn(h: PjHandle, name: *const u8, len: usize, v: PjHandle) -> i32,
    pub call: unsafe extern "C" fn(callable: PjHandle, args: *const PjHandle, nargs: usize) -> PjHandle,
    pub len: unsafe extern "C" fn(h: PjHandle, out: *mut usize) -> i32,
    pub getitem_index: unsafe extern "C" fn(h: PjHandle, i: isize) -> PjHandle,
    pub list_new: unsafe extern "C" fn() -> PjHandle,
    pub list_append: unsafe extern "C" fn(list: PjHandle, item: PjHandle) -> i32,
    pub tuple_new: unsafe extern "C" fn(items: *const PjHandle, n: usize) -> PjHandle,
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::mem::{align_of, offset_of, size_of};

    // The sizes and offsets ExtAbi.java's layouts and abi.py's ctypes mirrors use (64-bit targets only, design D6).
    #[test]
    fn layouts_are_the_documented_ones() {
        assert_eq!(size_of::<PjBuf>(), 24);
        assert_eq!(size_of::<PjFunctionDef>(), 40);
        assert_eq!(offset_of!(PjFunctionDef, ptr), 32);
        assert_eq!(size_of::<PjExceptionDef>(), 32);
        assert_eq!(offset_of!(PjExceptionDef, doc), 16);
        assert_eq!(size_of::<PjModuleDef>(), 72);
        assert_eq!(offset_of!(PjModuleDef, free_buf), 64);
        assert_eq!(size_of::<PjApi>(), 16 + 34 * 8);
        assert_eq!(offset_of!(PjApi, err_set), 16);
        assert_eq!(offset_of!(PjApi, tuple_new), 16 + 33 * 8);
        assert_eq!(align_of::<PjApi>(), 8);
    }
}
