// SPDX-License-Identifier: GPL-3.0-or-later
//! Test-only native library for the pyJVM native loader tests. Never copied into a runtime build.

use std::sync::atomic::{AtomicU64, Ordering};

static COUNTER: AtomicU64 = AtomicU64::new(0);

/// The ABI version of this test library.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_abi() -> u32 {
    1
}

/// `a + b`, wrapping on overflow.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_add(a: i32, b: i32) -> i32 {
    a.wrapping_add(b)
}

/// The sum of `len` bytes at `data`.
///
/// # Safety
/// `data` must point to `len` readable bytes (it may be null only when `len` is 0).
#[no_mangle]
pub unsafe extern "C" fn pyjvm_testlib_sum(data: *const u8, len: usize) -> u64 {
    if len == 0 {
        return 0;
    }
    std::slice::from_raw_parts(data, len)
        .iter()
        .map(|&b| u64::from(b))
        .sum()
}

/// Calls `f(x)` through the given upcall and returns its result.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_apply(f: extern "C" fn(i64) -> i64, x: i64) -> i64 {
    f(x)
}

/// Increments a process-wide counter and returns the new value (1 on the first call).
#[no_mangle]
pub extern "C" fn pyjvm_testlib_bump() -> u64 {
    COUNTER.fetch_add(1, Ordering::SeqCst) + 1
}

/// Quotient and remainder of `pyjvm_testlib_div` (8 bytes: returned in a register on both ABIs).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DivResult {
    pub quot: i32,
    pub rem: i32,
}

/// `a / b` and `a % b`, truncating like C's `div` (wrapping for `i32::MIN / -1`; `b == 0` gives `{0, 0}`).
#[no_mangle]
pub extern "C" fn pyjvm_testlib_div(a: i32, b: i32) -> DivResult {
    match (a.checked_div(b), a.checked_rem(b)) {
        (Some(quot), Some(rem)) => DivResult { quot, rem },
        _ if b == -1 => DivResult { quot: a.wrapping_neg(), rem: 0 },
        _ => DivResult { quot: 0, rem: 0 },
    }
}

/// Three 64-bit integers (24 bytes: returned through a hidden pointer on both ABIs).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Big {
    pub a: i64,
    pub b: i64,
    pub c: i64,
}

/// `{1, -2, 3}`.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_big() -> Big {
    Big { a: 1, b: -2, c: 3 }
}

/// Two doubles (16 bytes: an SSE register pair on SysV x86-64, by reference on Win64).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Dd {
    pub x: f64,
    pub y: f64,
}

/// `d.x * 10 + d.y`.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_dd(d: Dd) -> f64 {
    d.x * 10.0 + d.y
}

/// Calls `cb(v)` on a new OS thread (one the caller's runtime has never seen), joins it and returns the result.
/// Returns `i64::MIN` if the thread could not be joined.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_call_on_thread(cb: extern "C" fn(i64) -> i64, v: i64) -> i64 {
    std::thread::spawn(move || cb(v)).join().unwrap_or(i64::MIN)
}

extern "C" {
    #[cfg(windows)]
    fn _errno() -> *mut i32;
    #[cfg(all(unix, not(target_os = "macos")))]
    fn __errno_location() -> *mut i32;
    #[cfg(target_os = "macos")]
    fn __error() -> *mut i32;
}

fn errno_cell() -> *mut i32 {
    // SAFETY: each returns the calling thread's errno cell of the C runtime.
    unsafe {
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
}

/// Sets the calling thread's real `errno` (the C runtime's: `ucrtbase` on Windows, libc elsewhere) to `v`.
#[no_mangle]
pub extern "C" fn pyjvm_testlib_set_errno(v: i32) {
    let p = errno_cell();
    if !p.is_null() {
        // SAFETY: a non-NULL errno cell is writable by its own thread.
        unsafe { *p = v };
    }
}

#[cfg(test)]
mod ctypes_tests {
    use super::*;

    extern "C" fn plus_one(x: i64) -> i64 {
        x + 1
    }

    #[test]
    fn div_truncates_like_c() {
        assert_eq!(pyjvm_testlib_div(-7, 2), DivResult { quot: -3, rem: -1 });
        assert_eq!(pyjvm_testlib_div(i32::MIN, -1), DivResult { quot: i32::MIN, rem: 0 });
        assert_eq!(pyjvm_testlib_div(1, 0), DivResult { quot: 0, rem: 0 });
    }

    #[test]
    fn structures_by_value() {
        assert_eq!(pyjvm_testlib_big(), Big { a: 1, b: -2, c: 3 });
        assert_eq!(pyjvm_testlib_dd(Dd { x: 1.5, y: 0.25 }), 15.25);
    }

    #[test]
    fn call_on_thread_runs_elsewhere() {
        assert_eq!(pyjvm_testlib_call_on_thread(plus_one, 41), 42);
    }

    #[test]
    fn set_errno_sets_the_real_errno() {
        pyjvm_testlib_set_errno(34);
        assert_eq!(unsafe { *errno_cell() }, 34);
        pyjvm_testlib_set_errno(0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    extern "C" fn double(x: i64) -> i64 {
        x * 2
    }

    #[test]
    fn abi_is_one() {
        assert_eq!(pyjvm_testlib_abi(), 1);
    }

    #[test]
    fn add_wraps() {
        assert_eq!(pyjvm_testlib_add(2, 3), 5);
        assert_eq!(pyjvm_testlib_add(i32::MAX, 1), i32::MIN);
    }

    #[test]
    fn sum_adds_bytes() {
        let data = [1u8, 2, 3, 250];
        assert_eq!(unsafe { pyjvm_testlib_sum(data.as_ptr(), data.len()) }, 256);
        assert_eq!(unsafe { pyjvm_testlib_sum(std::ptr::null(), 0) }, 0);
    }

    #[test]
    fn apply_calls_back() {
        assert_eq!(pyjvm_testlib_apply(double, 21), 42);
    }

    #[test]
    fn bump_counts_up() {
        let first = pyjvm_testlib_bump();
        assert_eq!(pyjvm_testlib_bump(), first + 1);
    }
}
