// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! Unit tests of the helper (run by `tools/native_build.py test`). Plan 1.10 C1: structures passed or returned by
//! value are naturally aligned, except the packed test, which is Windows-only.

use super::*;
use core::ffi::c_char;
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};

/// A cif for `rtype(atypes...)`; panics (test failure) when libffi refuses it.
fn cif(rtype: *mut ffi_type, atypes: &[*mut ffi_type], nfixed: i32) -> *mut ffi_cif {
    let mut status = 99;
    let c = unsafe { pyjvm_ffi_cif_new(rtype, atypes.as_ptr(), atypes.len() as u32, nfixed, &mut status) };
    assert!(!c.is_null(), "cif_new failed with status {status}");
    assert_eq!(status, 0);
    c
}

fn t(code: u32) -> *mut ffi_type {
    let p = pyjvm_ffi_type(code);
    assert!(!p.is_null(), "type {code}");
    p
}

/// Calls `f` through a fresh cif with one argument and returns the 16-byte result buffer.
fn call1<A>(code: u32, f: *const c_void, mut arg: A) -> [u8; 16] {
    let c = cif(t(code), &[t(code)], -1);
    let mut ret = [0u8; 16];
    let mut args = [&mut arg as *mut A as *mut c_void];
    unsafe {
        pyjvm_ffi_call(c, f, ret.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        pyjvm_ffi_cif_free(c);
    }
    ret
}

fn word(ret: &[u8; 16]) -> u64 {
    let mut b = [0u8; 8];
    b.copy_from_slice(&ret[..8]);
    u64::from_le_bytes(b)
}

static VOID_CALLED: AtomicBool = AtomicBool::new(false);
extern "C" fn f_void() {
    VOID_CALLED.store(true, Ordering::SeqCst);
}
extern "C" fn f_u8(x: u8) -> u8 {
    x.wrapping_add(1)
}
extern "C" fn f_i8(x: i8) -> i8 {
    -x
}
extern "C" fn f_u16(x: u16) -> u16 {
    x.wrapping_add(1)
}
extern "C" fn f_i16(x: i16) -> i16 {
    -x
}
extern "C" fn f_u32(x: u32) -> u32 {
    x.wrapping_add(1)
}
extern "C" fn f_i32(x: i32) -> i32 {
    -x
}
extern "C" fn f_u64(x: u64) -> u64 {
    x.wrapping_add(1)
}
extern "C" fn f_i64(x: i64) -> i64 {
    -x
}
extern "C" fn f_f32(x: f32) -> f32 {
    x * 2.0
}
extern "C" fn f_f64(x: f64) -> f64 {
    x * 2.0
}
extern "C" fn f_ptr(x: *const u8) -> *const u8 {
    x.wrapping_add(1)
}

#[test]
fn abi_is_one_and_codes_are_libffi_descriptors() {
    assert_eq!(pyjvm_ffi_abi(), 1);
    let mut seen = Vec::new();
    for code in 0..13 {
        let p = t(code);
        assert!(!seen.contains(&p), "code {code} repeats a descriptor");
        seen.push(p);
    }
    assert!(pyjvm_ffi_type(13).is_null());
    assert!(pyjvm_ffi_type(u32::MAX).is_null());
    let sizes: Vec<usize> = (1..12).map(|c| unsafe { (*t(c)).size }).collect();
    assert_eq!(sizes, [1, 1, 2, 2, 4, 4, 8, 8, 4, 8, 8]);
}

#[test]
fn every_builtin_type_code_calls() {
    let c = cif(t(0), &[], -1);
    let mut ret = [0u8; 16];
    unsafe { pyjvm_ffi_call(c, f_void as *const c_void, ret.as_mut_ptr() as *mut c_void, null_mut(), 0) };
    unsafe { pyjvm_ffi_cif_free(c) };
    assert!(VOID_CALLED.load(Ordering::SeqCst));
    assert_eq!(word(&call1(1, f_u8 as *const c_void, 254u8)) as u8, 255);
    assert_eq!(word(&call1(2, f_i8 as *const c_void, 5i8)) as i64, -5); // widened to ffi_sarg
    assert_eq!(word(&call1(3, f_u16 as *const c_void, 65534u16)) as u16, 65535);
    assert_eq!(word(&call1(4, f_i16 as *const c_void, 300i16)) as i64, -300);
    assert_eq!(word(&call1(5, f_u32 as *const c_void, 7u32)) as u32, 8);
    assert_eq!(word(&call1(6, f_i32 as *const c_void, 70000i32)) as i64, -70000);
    assert_eq!(word(&call1(7, f_u64 as *const c_void, u64::MAX - 1)), u64::MAX);
    assert_eq!(word(&call1(8, f_i64 as *const c_void, 5_000_000_000i64)) as i64, -5_000_000_000);
    let r = call1(9, f_f32 as *const c_void, 1.25f32);
    assert_eq!(f32::from_le_bytes([r[0], r[1], r[2], r[3]]), 2.5);
    assert_eq!(f64::from_bits(word(&call1(10, f_f64 as *const c_void, -1.5f64))), -3.0);
    let base = [0u8; 4];
    assert_eq!(word(&call1(11, f_ptr as *const c_void, base.as_ptr())) as usize, base.as_ptr() as usize + 1);
}

#[cfg(windows)]
#[test]
fn longdouble_is_double_on_windows() {
    assert_eq!(unsafe { (*t(12)).size }, 8);
    assert_eq!(f64::from_bits(word(&call1(12, f_f64 as *const c_void, 4.0f64))), 8.0);
}

#[cfg(all(unix, not(target_os = "macos")))]
#[link(name = "m")]
extern "C" {
    fn fabsl();
}

#[cfg(all(unix, not(target_os = "macos")))]
#[test]
fn longdouble_is_x87_extended_on_linux() {
    assert_eq!(unsafe { (*t(12)).size }, 16);
    // -1.5 in the 80-bit format: mantissa 0xC000_0000_0000_0000 (explicit integer bit), sign and exponent 0xBFFF.
    let mut arg = [0u8; 16];
    arg[..8].copy_from_slice(&0xC000_0000_0000_0000u64.to_le_bytes());
    arg[8..10].copy_from_slice(&0xBFFFu16.to_le_bytes());
    let r = call1(12, fabsl as *const c_void, arg);
    assert_eq!(&r[..8], &0xC000_0000_0000_0000u64.to_le_bytes());
    assert_eq!(&r[8..10], &0x3FFFu16.to_le_bytes());
}

#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
struct S2 {
    a: i32,
    b: i32,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct D2 {
    x: f64,
    y: f64,
}
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
struct S24 {
    a: i64,
    b: i64,
    c: i64,
}
extern "C" fn make_s2(a: i32, b: i32) -> S2 {
    S2 { a, b }
}
extern "C" fn sum_s2(s: S2) -> i32 {
    s.a * 10 + s.b
}
extern "C" fn dot_d2(a: D2, b: D2) -> f64 {
    a.x * b.x + a.y * b.y
}
extern "C" fn make_s24(a: i64, b: i64, c: i64) -> S24 {
    S24 { a, b, c }
}

fn struct_of(size: usize, align: u16, elems: &[*mut ffi_type]) -> *mut ffi_type {
    let s = unsafe { pyjvm_ffi_struct_type(size, align, elems.as_ptr(), elems.len()) };
    assert!(!s.is_null());
    s
}

#[test]
fn structures_by_value_both_ways() {
    unsafe {
        let s2 = struct_of(8, 4, &[t(6), t(6)]);
        assert_eq!(((*s2).size, (*s2).alignment, (*s2).type_), (8, 4, FFI_TYPE_STRUCT));
        // returned
        let c = cif(s2, &[t(6), t(6)], -1);
        let (mut a, mut b) = (-3i32, 9i32);
        let mut args = [&mut a as *mut i32 as *mut c_void, &mut b as *mut i32 as *mut c_void];
        let mut ret = S2 { a: 0, b: 0 };
        let mut big = [0u8; 16];
        pyjvm_ffi_call(c, make_s2 as *const c_void, big.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        core::ptr::copy_nonoverlapping(big.as_ptr(), &mut ret as *mut S2 as *mut u8, 8);
        assert_eq!(ret, S2 { a: -3, b: 9 });
        pyjvm_ffi_cif_free(c);
        // passed
        let c = cif(t(6), &[s2], -1);
        let mut arg = S2 { a: 4, b: 2 };
        let mut args = [&mut arg as *mut S2 as *mut c_void];
        let mut r = [0u8; 16];
        pyjvm_ffi_call(c, sum_s2 as *const c_void, r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(word(&r) as i32, 42);
        pyjvm_ffi_cif_free(c);
        // two doubles passed (an SSE pair on SysV, by reference on Win64)
        let d2 = struct_of(16, 8, &[t(10), t(10)]);
        let c = cif(t(10), &[d2, d2], -1);
        let (mut p, mut q) = (D2 { x: 1.0, y: 2.0 }, D2 { x: 3.0, y: 4.0 });
        let mut args = [&mut p as *mut D2 as *mut c_void, &mut q as *mut D2 as *mut c_void];
        let mut r = [0u8; 16];
        pyjvm_ffi_call(c, dot_d2 as *const c_void, r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(f64::from_bits(word(&r)), 11.0);
        pyjvm_ffi_cif_free(c);
        // 24 bytes returned through a hidden pointer on both ABIs
        let s24 = struct_of(24, 8, &[t(8), t(8), t(8)]);
        let c = cif(s24, &[t(8), t(8), t(8)], -1);
        let (mut x, mut y, mut z) = (1i64, -2i64, 3i64);
        let mut args = [&mut x as *mut i64 as *mut c_void, &mut y as *mut i64 as *mut c_void,
                        &mut z as *mut i64 as *mut c_void];
        let mut out = S24 { a: 0, b: 0, c: 0 };
        pyjvm_ffi_call(c, make_s24 as *const c_void, &mut out as *mut S24 as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(out, S24 { a: 1, b: -2, c: 3 });
        pyjvm_ffi_cif_free(c);
        pyjvm_ffi_struct_type_free(s2);
        pyjvm_ffi_struct_type_free(d2);
        pyjvm_ffi_struct_type_free(s24);
    }
}

#[cfg(windows)]
#[repr(C, packed)]
#[derive(Clone, Copy)]
struct P5 {
    c: u8,
    i: i32,
}
#[cfg(windows)]
extern "C" fn make_p5(c: u8, i: i32) -> P5 {
    P5 { c, i }
}
#[cfg(windows)]
extern "C" fn sum_p5(p: P5) -> i32 {
    let i = p.i;
    i32::from(p.c) * 1000 + i
}

/// Packed by value: Windows only (plan 1.10 C1; on Linux libffi classifies it wrongly, as CPython does).
#[cfg(windows)]
#[test]
fn packed_structure_by_value_on_windows() {
    unsafe {
        let p5 = struct_of(5, 1, &[t(1), t(6)]);
        let c = cif(p5, &[t(1), t(6)], -1);
        let (mut a, mut b) = (9u8, 70000i32);
        let mut args = [&mut a as *mut u8 as *mut c_void, &mut b as *mut i32 as *mut c_void];
        let mut r = [0u8; 16];
        pyjvm_ffi_call(c, make_p5 as *const c_void, r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(r[0], 9);
        assert_eq!(i32::from_le_bytes([r[1], r[2], r[3], r[4]]), 70000);
        pyjvm_ffi_cif_free(c);
        let c = cif(t(6), &[p5], -1);
        let mut arg = P5 { c: 3, i: -5 };
        let mut args = [&mut arg as *mut P5 as *mut c_void];
        let mut r = [0u8; 16];
        pyjvm_ffi_call(c, sum_p5 as *const c_void, r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(word(&r) as i32, 2995);
        pyjvm_ffi_cif_free(c);
        pyjvm_ffi_struct_type_free(p5);
    }
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn LoadLibraryA(name: *const c_char) -> *mut c_void;
    fn GetProcAddress(m: *mut c_void, name: *const c_char) -> *const c_void;
}

/// The C library's `snprintf` (Windows: `msvcrt._snprintf`; `ucrtbase` does not export one).
fn snprintf_addr() -> *const c_void {
    #[cfg(windows)]
    unsafe {
        let m = LoadLibraryA(c"msvcrt.dll".as_ptr());
        assert!(!m.is_null());
        let f = GetProcAddress(m, c"_snprintf".as_ptr());
        assert!(!f.is_null());
        f
    }
    #[cfg(not(windows))]
    {
        extern "C" {
            fn snprintf(buf: *mut c_char, n: usize, fmt: *const c_char, ...) -> i32;
        }
        snprintf as *const c_void
    }
}

#[test]
fn variadic_call() {
    unsafe {
        let types = [t(11), t(7), t(11), t(6), t(11), t(10)];
        let c = cif(t(6), &types, 3);
        let mut buf = [0u8; 64];
        let mut pbuf = buf.as_mut_ptr();
        let mut n = 64u64;
        let mut fmt = c"%d %s %.2f".as_ptr();
        let mut i = 7i32;
        let mut s = c"x".as_ptr();
        let mut d = 1.5f64;
        let mut args = [&mut pbuf as *mut _ as *mut c_void, &mut n as *mut u64 as *mut c_void,
                        &mut fmt as *mut _ as *mut c_void, &mut i as *mut i32 as *mut c_void,
                        &mut s as *mut _ as *mut c_void, &mut d as *mut f64 as *mut c_void];
        let mut r = [0u8; 16];
        pyjvm_ffi_call(c, snprintf_addr(), r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0);
        assert_eq!(word(&r) as i32, 8);
        assert_eq!(&buf[..9], b"7 x 1.50\0");
        pyjvm_ffi_cif_free(c);
    }
}

#[test]
fn refused_cifs_report_their_status() {
    unsafe {
        // a float in the variadic part (default promotions make it a double): libffi says FFI_BAD_ARGTYPE
        let mut status = 99;
        let types = [t(11), t(9)];
        assert!(pyjvm_ffi_cif_new(t(6), types.as_ptr(), 2, 1, &mut status).is_null());
        assert_eq!(status, ffi_status_FFI_BAD_ARGTYPE as i32);
        // more fixed arguments than arguments
        status = 99;
        assert!(pyjvm_ffi_cif_new(t(6), types.as_ptr(), 2, 3, &mut status).is_null());
        assert_eq!(status, ffi_status_FFI_BAD_ARGTYPE as i32);
        // a NULL status pointer is allowed
        assert!(pyjvm_ffi_cif_new(t(6), types.as_ptr(), 2, 3, null_mut()).is_null());
    }
}

extern "C" fn set_errno_34() -> i32 {
    unsafe { *errno_ptr() = 34 };
    0
}

extern "C" fn returns_0() -> i32 {
    0
}

/// Calls the no-argument function `f` (returning an int) through the prepared cif `c`; allocates nothing, so the real
/// errno and last error are only touched by the call itself.
unsafe fn call0(c: *mut ffi_cif, f: *const c_void, flags: u32) {
    let mut r = [0u8; 16];
    pyjvm_ffi_call(c, f, r.as_mut_ptr() as *mut c_void, null_mut(), flags);
}

#[test]
fn errno_is_swapped_with_the_private_copy() {
    let c = cif(t(6), &[], -1);
    unsafe {
        *errno_ptr() = 7;
        pyjvm_ffi_errno_set(0);
        call0(c, set_errno_34 as *const c_void, USE_ERRNO);
        assert_eq!(pyjvm_ffi_errno_get(), 34); // the callee's errno went to the private copy
        assert_eq!(*errno_ptr(), 7); // the real errno is what it was
        // the private copy goes in: a callee that leaves errno alone hands it back unchanged
        assert_eq!(pyjvm_ffi_errno_set(55), 34);
        call0(c, returns_0 as *const c_void, USE_ERRNO);
        assert_eq!(pyjvm_ffi_errno_get(), 55);
        assert_eq!(*errno_ptr(), 7);
        // without the flag nothing is swapped
        pyjvm_ffi_errno_set(1);
        call0(c, set_errno_34 as *const c_void, 0);
        assert_eq!(pyjvm_ffi_errno_get(), 1);
        assert_eq!(*errno_ptr(), 34);
        pyjvm_ffi_cif_free(c);
    }
}

#[test]
fn private_copies_are_per_thread() {
    pyjvm_ffi_errno_set(11);
    pyjvm_ffi_lasterror_set(12);
    let other = std::thread::spawn(|| (pyjvm_ffi_errno_get(), pyjvm_ffi_lasterror_get(), pyjvm_ffi_errno_set(5)))
        .join()
        .expect("thread");
    assert_eq!(other, (0, 0, 0));
    assert_eq!((pyjvm_ffi_errno_get(), pyjvm_ffi_lasterror_get()), (11, 12));
}

#[cfg(windows)]
extern "C" fn set_last_error_5() -> i32 {
    unsafe { SetLastError(5) };
    0
}

#[cfg(windows)]
#[test]
fn last_error_is_swapped_on_windows() {
    let c = cif(t(6), &[], -1);
    unsafe {
        pyjvm_ffi_lasterror_set(0);
        SetLastError(77);
        call0(c, set_last_error_5 as *const c_void, USE_LASTERROR);
        let real = GetLastError();
        assert_eq!(real, 77);
        assert_eq!(pyjvm_ffi_lasterror_get(), 5);
        SetLastError(77);
        call0(c, set_last_error_5 as *const c_void, 0);
        let real = GetLastError();
        assert_eq!(real, 5);
        assert_eq!(pyjvm_ffi_lasterror_get(), 5);
        pyjvm_ffi_cif_free(c);
    }
}

#[cfg(not(windows))]
#[test]
fn last_error_flag_is_ignored_elsewhere() {
    let c = cif(t(6), &[], -1);
    pyjvm_ffi_lasterror_set(9);
    unsafe {
        call0(c, returns_0 as *const c_void, USE_LASTERROR);
        pyjvm_ffi_cif_free(c);
    }
    assert_eq!(pyjvm_ffi_lasterror_get(), 9);
}

static SEEN_ERRNO: AtomicI32 = AtomicI32::new(-1);
/// The closure id whose calls record the errno they see (no other test uses it).
const ERRNO_ID: u64 = 4_000_000;

/// `x -> 2x + id`, as the runtime's upcall stub would compute it.
unsafe extern "C" fn upcall(_cif: *mut ffi_cif, ret: *mut c_void, args: *mut *mut c_void, id: u64) {
    let x = *(*args as *const i64);
    *(ret as *mut i64) = x * 2 + id as i64;
    if id == ERRNO_ID {
        SEEN_ERRNO.store(*errno_ptr(), Ordering::SeqCst);
    }
}

fn closure(c: *mut ffi_cif, id: u64, flags: u32) -> (*mut c_void, extern "C" fn(i64) -> i64) {
    let mut code: *mut c_void = null_mut();
    let h = unsafe { pyjvm_ffi_closure_new(c, Some(upcall), id, flags, &mut code) };
    assert!(!h.is_null() && !code.is_null());
    (h, unsafe { core::mem::transmute::<*mut c_void, extern "C" fn(i64) -> i64>(code) })
}

#[test]
fn closure_called_directly_through_libffi_and_from_a_thread() {
    let c = cif(t(8), &[t(8)], -1);
    let (h, f) = closure(c, 1000, 0);
    assert_eq!(f(21), 1042);
    // through pyjvm_ffi_call, as C code reached from Java would call it
    let mut x = 5i64;
    let mut args = [&mut x as *mut i64 as *mut c_void];
    let mut r = [0u8; 16];
    unsafe { pyjvm_ffi_call(c, f as *const c_void, r.as_mut_ptr() as *mut c_void, args.as_mut_ptr(), 0) };
    assert_eq!(word(&r) as i64, 1010);
    // from a thread that is not the creator
    let sum = std::thread::spawn(move || (0..1000).map(|i| f(i)).sum::<i64>()).join().expect("thread");
    assert_eq!(sum, 999 * 1000 + 1000 * 1000);
    unsafe {
        pyjvm_ffi_closure_free(h);
        pyjvm_ffi_cif_free(c);
    }
}

#[test]
fn closure_swaps_errno_like_a_call() {
    let c = cif(t(8), &[t(8)], -1);
    let (h, f) = closure(c, ERRNO_ID, USE_ERRNO);
    unsafe {
        *errno_ptr() = 7;
        pyjvm_ffi_errno_set(55);
        assert_eq!(f(1), 2 + ERRNO_ID as i64);
        assert_eq!(SEEN_ERRNO.load(Ordering::SeqCst), 55); // the callback ran with the private copy as errno
        assert_eq!(*errno_ptr(), 7);
        pyjvm_ffi_closure_free(h);
        pyjvm_ffi_cif_free(c);
    }
}

#[test]
fn closure_new_and_free_ten_thousand_times() {
    let c = cif(t(8), &[t(8)], -1);
    for i in 0..10_000u64 {
        let (h, f) = closure(c, i, 0);
        if i % 1000 == 0 {
            assert_eq!(f(1), 2 + i as i64);
        }
        unsafe { pyjvm_ffi_closure_free(h) };
    }
    unsafe { pyjvm_ffi_cif_free(c) };
}

#[test]
fn closure_new_refuses_null_upcall_and_null_code() {
    let c = cif(t(8), &[t(8)], -1);
    let mut code: *mut c_void = null_mut();
    unsafe {
        assert!(pyjvm_ffi_closure_new(c, None, 1, 0, &mut code).is_null());
        assert!(code.is_null());
        assert!(pyjvm_ffi_closure_new(c, Some(upcall), 1, 0, null_mut()).is_null());
        pyjvm_ffi_closure_free(null_mut());
        pyjvm_ffi_cif_free(c);
    }
}

#[test]
fn alloc_is_zeroed_and_memmove_memset_addresses_work() {
    unsafe {
        let z = pyjvm_ffi_alloc(0);
        assert!(!z.is_null());
        pyjvm_ffi_free(z);
        let p = pyjvm_ffi_alloc(64) as *mut u8;
        assert!(!p.is_null());
        assert!((0..64).all(|i| *p.add(i) == 0));
        let set = core::mem::transmute::<*const c_void, unsafe extern "C" fn(*mut c_void, i32, usize) -> *mut c_void>(
            pyjvm_ffi_memset_addr(),
        );
        set(p as *mut c_void, 0x5a, 4);
        let mv = core::mem::transmute::<
            *const c_void,
            unsafe extern "C" fn(*mut c_void, *const c_void, usize) -> *mut c_void,
        >(pyjvm_ffi_memmove_addr());
        mv(p.add(2) as *mut c_void, p as *const c_void, 4);
        assert_eq!(core::slice::from_raw_parts(p, 7), &[0x5a, 0x5a, 0x5a, 0x5a, 0x5a, 0x5a, 0]);
        pyjvm_ffi_free(p as *mut c_void);
        pyjvm_ffi_free(null_mut());
    }
}
