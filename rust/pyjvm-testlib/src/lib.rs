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
