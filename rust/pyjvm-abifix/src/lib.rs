// SPDX-License-Identifier: GPL-3.0-or-later
//! `pyjvm_abifix`: the test fixture of the pyJVM extension ABI v0.1 (ticket Q2 E3, `tests/test_ext_abi.py`), written
//! against `pyjvm-sys` only, by hand (no macros). Never copied into a runtime build.
//!
//! Every function uses the handle path (`PjHandleFn`) and exercises one API entry or a small group of them; the twin
//! `tests/ext/twins/pyjvm_abifix.py` is the same module in plain Python, the oracle the tests compare with.
//!
//! Besides the init symbol the library exports two test hooks: `pyjvm_abifix_sizes` (the sizes of the ABI structs
//! as this compiler lays them out, which the runtime's layouts and `pyjvm315/ext/abi.py` must equal) and
//! `pyjvm_abifix_init_calls` (how many times init ran in this process). `PYJVM_ABIFIX_FAIL_INIT=error` (or `silent`)
//! makes init fail with (or without) an error set, when it is given an API table; `=pending` makes it return its table
//! with an error set; `=misaligned` makes it return its table's address plus one. A second init symbol, `pyjvm_ext_init_pyjvm_abifix2`, gives a smaller module `pyjvm_abifix2`
//! (two functions, no exceptions): a renamed copy of the library with its own descriptor is a second extension.
#![allow(clippy::missing_safety_doc)]

use core::ffi::{c_char, c_void, CStr};
use core::mem::size_of;
use core::ptr::{null, null_mut};
use pyjvm_sys::{
    kind, PjApi, PjBuf, PjExceptionDef, PjFunctionDef, PjHandle, PjHandleFn, PjModuleDef, ABI_MAJOR, ABI_MINOR,
    FLAG_HANDLE_PATH,
};
use std::alloc::{dealloc, Layout};
use std::sync::atomic::{AtomicPtr, AtomicU32, AtomicU64, Ordering};
use std::sync::OnceLock;

static API: AtomicPtr<PjApi> = AtomicPtr::new(null_mut());
/// The id the runtime gives `AbiFixError` (written through its `id_slot`).
static ERROR_ID: AtomicU32 = AtomicU32::new(0);
static INIT_CALLS: AtomicU64 = AtomicU64::new(0);
/// `global_roundtrip`'s global handle (0: none).
static STORED: AtomicU64 = AtomicU64::new(0);
/// `stash`'s local handle, kept past its call on purpose.
static STASHED: AtomicU64 = AtomicU64::new(0);
/// The module table (its address), built once.
static DEF: OnceLock<usize> = OnceLock::new();
const VERSION: &str = concat!(env!("CARGO_PKG_VERSION"), "\0");

fn api() -> Option<&'static PjApi> {
    let p = API.load(Ordering::Acquire);
    if p.is_null() {
        None
    } else {
        // SAFETY: the runtime's table lives for the life of the process (it is allocated in Arena.global()).
        Some(unsafe { &*p })
    }
}

unsafe fn err(a: &PjApi, k: u32, msg: &str) -> i32 {
    (a.err_set)(k, msg.as_ptr(), msg.len());
    -1
}

/// Stores a handle result; 0 means the API call failed with an error set.
unsafe fn put(out: *mut PjHandle, h: PjHandle) -> i32 {
    if h == 0 {
        return -1;
    }
    *out = h;
    0
}

unsafe fn args<'a>(a: &PjApi, f: &str, ptr: *const PjHandle, nargs: usize, want: usize) -> Option<&'a [PjHandle]> {
    if nargs != want || (want > 0 && ptr.is_null()) {
        err(a, kind::SYSTEM_ERROR, &format!("pyjvm_abifix.{f}: expected {want} arguments, got {nargs}"));
        return None;
    }
    if want == 0 {
        return Some(&[]);
    }
    Some(core::slice::from_raw_parts(ptr, nargs))
}

/// A runtime-owned buffer as a slice (valid until the current extension call returns); None with an error set.
unsafe fn buf<'a>(r: i32, b: &PjBuf) -> Option<&'a [u8]> {
    if r != 0 {
        return None;
    }
    if b.len == 0 || b.ptr.is_null() {
        return Some(&[]);
    }
    Some(core::slice::from_raw_parts(b.ptr, b.len))
}

fn empty() -> PjBuf {
    PjBuf { ptr: null_mut(), len: 0, cap: 0 }
}

unsafe fn utf8<'a>(a: &PjApi, h: PjHandle) -> Option<&'a [u8]> {
    let mut b = empty();
    let r = (a.str_as_utf8)(h, &mut b);
    buf(r, &b)
}

unsafe fn is_none(a: &PjApi, h: PjHandle) -> Option<bool> {
    let mut b = empty();
    let r = (a.type_name)(h, &mut b);
    buf(r, &b).map(|t| t == b"NoneType")
}

/// A handle-path function taking exactly `$n` arguments.
macro_rules! handle_fn {
    ($name:ident, $n:expr, |$a:ident, $x:ident, $out:ident| $body:block) => {
        unsafe extern "C" fn $name(args_ptr: *const PjHandle, nargs: usize, $out: *mut PjHandle) -> i32 {
            let Some($a) = api() else { return -1 };
            let Some($x) = args($a, stringify!($name), args_ptr, nargs, $n) else { return -1 };
            $body
        }
    };
}

// ---- round trips: each value is converted out of its object and back into a new one --------------------------------

handle_fn!(rt_none, 1, |a, _x, out| { put(out, (a.none)()) });

handle_fn!(rt_bool, 1, |a, x, out| {
    let t = (a.is_true)(x[0]);
    if t < 0 {
        return -1;
    }
    put(out, (a.bool_new)(t as u8))
});

handle_fn!(rt_int_i64, 1, |a, x, out| {
    let mut v = 0i64;
    if (a.int_as_i64)(x[0], &mut v) != 0 {
        return -1;
    }
    put(out, (a.int_from_i64)(v))
});

handle_fn!(rt_int_u64, 1, |a, x, out| {
    let mut v = 0u64;
    if (a.int_as_u64)(x[0], &mut v) != 0 {
        return -1;
    }
    put(out, (a.int_from_u64)(v))
});

handle_fn!(rt_float, 1, |a, x, out| {
    let mut v = 0f64;
    if (a.float_as_f64)(x[0], &mut v) != 0 {
        return -1;
    }
    put(out, (a.float_new)(v))
});

handle_fn!(rt_str, 1, |a, x, out| {
    let Some(s) = utf8(a, x[0]) else { return -1 };
    put(out, (a.str_new)(s.as_ptr(), s.len()))
});

handle_fn!(rt_bytes, 1, |a, x, out| {
    let mut b = empty();
    let r = (a.bytes_as)(x[0], &mut b);
    let Some(s) = buf(r, &b) else { return -1 };
    put(out, (a.bytes_new)(s.as_ptr(), s.len()))
});

// ---- object protocol ---------------------------------------------------------------------------------------------

handle_fn!(type_of, 1, |a, x, out| {
    let mut b = empty();
    let r = (a.type_name)(x[0], &mut b);
    let Some(s) = buf(r, &b) else { return -1 };
    put(out, (a.str_new)(s.as_ptr(), s.len()))
});

handle_fn!(repr_str, 1, |a, x, out| {
    let r = (a.repr_of)(x[0]);
    if r == 0 {
        return -1;
    }
    let s = (a.str_of)(x[0]);
    if s == 0 {
        return -1;
    }
    let items = [r, s];
    put(out, (a.tuple_new)(items.as_ptr(), items.len()))
});

handle_fn!(attr_get, 2, |a, x, out| {
    let Some(name) = utf8(a, x[1]) else { return -1 };
    put(out, (a.getattr)(x[0], name.as_ptr(), name.len()))
});

handle_fn!(attr_set, 3, |a, x, out| {
    let Some(name) = utf8(a, x[1]) else { return -1 };
    if (a.setattr)(x[0], name.as_ptr(), name.len(), x[2]) != 0 {
        return -1;
    }
    put(out, (a.none)())
});

handle_fn!(call1, 2, |a, x, out| { put(out, (a.call)(x[0], &x[1], 1)) });

handle_fn!(seq_len, 1, |a, x, out| {
    let mut n = 0usize;
    if (a.len)(x[0], &mut n) != 0 {
        return -1;
    }
    put(out, (a.int_from_u64)(n as u64))
});

handle_fn!(seq_item, 2, |a, x, out| {
    let mut i = 0i64;
    if (a.int_as_i64)(x[1], &mut i) != 0 {
        return -1;
    }
    put(out, (a.getitem_index)(x[0], i as isize))
});

handle_fn!(make_list, 1, |a, x, out| {
    let mut n = 0usize;
    if (a.len)(x[0], &mut n) != 0 {
        return -1;
    }
    let list = (a.list_new)();
    if list == 0 {
        return -1;
    }
    for i in 0..n {
        let item = (a.getitem_index)(x[0], i as isize);
        if item == 0 || (a.list_append)(list, item) != 0 {
            return -1;
        }
        (a.handle_drop)(item);
    }
    put(out, list)
});

handle_fn!(make_tuple, 1, |a, x, out| {
    let mut n = 0usize;
    if (a.len)(x[0], &mut n) != 0 {
        return -1;
    }
    let mut items = Vec::with_capacity(n);
    for i in 0..n {
        let item = (a.getitem_index)(x[0], i as isize);
        if item == 0 {
            return -1;
        }
        items.push(item);
    }
    put(out, (a.tuple_new)(if items.is_empty() { null() } else { items.as_ptr() }, items.len()))
});

handle_fn!(truth, 1, |a, x, out| {
    let t = (a.is_true)(x[0]);
    if t < 0 {
        return -1;
    }
    put(out, (a.int_from_i64)(t as i64))
});

// ---- handles -----------------------------------------------------------------------------------------------------

// A duplicate of the argument's handle, after dropping the original and checking that the dropped one is refused.
handle_fn!(dup_drop, 1, |a, x, out| {
    let d = (a.handle_dup)(x[0]);
    if d == 0 {
        return -1;
    }
    (a.handle_drop)(x[0]);
    if (a.err_occurred)() != 0 {
        return -1;
    }
    let mut b = empty();
    if (a.type_name)(x[0], &mut b) == 0 {
        return err(a, kind::RUNTIME_ERROR, "dup_drop: a dropped handle was still usable");
    }
    if (a.err_occurred)() != 1 {
        return err(a, kind::SYSTEM_ERROR, "dup_drop: type_name failed without setting an error");
    }
    (a.err_clear)();
    put(out, d)
});

// Not None: keeps a global handle to it (dropping an older one) and returns None. None: returns the kept object
// and drops its global handle.
handle_fn!(global_roundtrip, 1, |a, x, out| {
    let Some(none) = is_none(a, x[0]) else { return -1 };
    if !none {
        let g = (a.global_new)(x[0]);
        if g == 0 {
            return -1;
        }
        let old = STORED.swap(g, Ordering::AcqRel);
        if old != 0 {
            (a.global_drop)(old);
            if (a.err_occurred)() != 0 {
                return -1;
            }
        }
        return put(out, (a.none)());
    }
    let g = STORED.swap(0, Ordering::AcqRel);
    if g == 0 {
        return err(a, kind::RUNTIME_ERROR, "global_roundtrip: nothing stored");
    }
    let h = (a.handle_dup)(g);
    (a.global_drop)(g);
    if h == 0 || (a.err_occurred)() != 0 {
        return -1;
    }
    put(out, h)
});

// Keeps the local handle of `x` past this call (on purpose); calls `then()` while this call is still running when
// it is not None, and returns its result.
handle_fn!(stash, 2, |a, x, out| {
    STASHED.store(x[0], Ordering::Release);
    let Some(none) = is_none(a, x[1]) else { return -1 };
    if none {
        return put(out, (a.none)());
    }
    put(out, (a.call)(x[1], null(), 0))
});

// Uses the stashed handle with one API entry (`op`: type, drop, dup, global or repr), which must refuse it.
handle_fn!(use_stashed, 1, |a, x, out| {
    let _ = out;
    let h = STASHED.load(Ordering::Acquire);
    if h == 0 {
        return err(a, kind::RUNTIME_ERROR, "use_stashed: nothing stashed");
    }
    let Some(op) = utf8(a, x[0]) else { return -1 };
    let mut b = empty();
    match op {
        b"type" => {
            (a.type_name)(h, &mut b);
        }
        b"drop" => (a.handle_drop)(h),
        b"dup" => {
            (a.handle_dup)(h);
        }
        b"global" => {
            (a.global_new)(h);
        }
        b"repr" => {
            (a.repr_of)(h);
        }
        _ => return err(a, kind::VALUE_ERROR, "use_stashed: op must be type, drop, dup, global or repr"),
    }
    if (a.err_occurred)() == 1 {
        return -1;
    }
    err(a, kind::RUNTIME_ERROR, "use_stashed: the stashed handle was still usable")
});

// ---- errors ------------------------------------------------------------------------------------------------------

handle_fn!(raise_kind, 2, |a, x, out| {
    let _ = out;
    let mut k = 0u64;
    if (a.int_as_u64)(x[0], &mut k) != 0 {
        return -1;
    }
    if k > u32::MAX as u64 {
        return err(a, kind::OVERFLOW_ERROR, "raise_kind: kind does not fit in u32");
    }
    let Some(msg) = utf8(a, x[1]) else { return -1 };
    (a.err_set)(k as u32, msg.as_ptr(), msg.len());
    -1
});

handle_fn!(raise_os, 3, |a, x, out| {
    let _ = out;
    let mut k = 0u64;
    if (a.int_as_u64)(x[0], &mut k) != 0 {
        return -1;
    }
    if k > u32::MAX as u64 {
        return err(a, kind::OVERFLOW_ERROR, "raise_os: kind does not fit in u32");
    }
    let mut e = 0i64;
    if (a.int_as_i64)(x[1], &mut e) != 0 {
        return -1;
    }
    if e < i32::MIN as i64 || e > i32::MAX as i64 {
        return err(a, kind::OVERFLOW_ERROR, "raise_os: errno does not fit in i32");
    }
    let Some(msg) = utf8(a, x[2]) else { return -1 };
    (a.err_set_os)(k as u32, e as i32, msg.as_ptr(), msg.len());
    -1
});

handle_fn!(raise_object, 1, |a, x, out| {
    let _ = out;
    (a.err_set_object)(x[0]);
    -1
});

// `f(x)`; when it raises, the exception is fetched (nothing is pending then) and set again.
handle_fn!(fetch_and_reraise, 2, |a, x, out| {
    let r = (a.call)(x[0], &x[1], 1);
    if r != 0 {
        return put(out, r);
    }
    if (a.err_occurred)() != 1 {
        return err(a, kind::SYSTEM_ERROR, "fetch_and_reraise: call failed without setting an error");
    }
    let e = (a.err_fetch)();
    if e == 0 {
        return err(a, kind::SYSTEM_ERROR, "fetch_and_reraise: err_fetch returned nothing");
    }
    if (a.err_occurred)() != 0 {
        return err(a, kind::SYSTEM_ERROR, "fetch_and_reraise: the error is still pending after err_fetch");
    }
    (a.err_set_object)(e);
    -1
});

handle_fn!(fail_silently, 0, |_a, _x, out| {
    let _ = out;
    -1
});

handle_fn!(ok_with_error, 0, |a, _x, out| {
    let msg = "set by ok_with_error";
    (a.err_set)(kind::VALUE_ERROR, msg.as_ptr(), msg.len());
    put(out, (a.none)())
});

handle_fn!(raise_own, 1, |a, x, out| {
    let _ = out;
    let id = ERROR_ID.load(Ordering::Acquire);
    if id == 0 {
        return err(a, kind::SYSTEM_ERROR, "raise_own: AbiFixError has no id");
    }
    let Some(msg) = utf8(a, x[0]) else { return -1 };
    (a.err_set)(id, msg.as_ptr(), msg.len());
    -1
});

// Typed parameters on the handle path: the runtime converts them (design D7) before the call, and the `str` result
// after it. Returns `"<a>|<b>|<flag>"`.
handle_fn!(typed_args, 3, |a, x, out| {
    let mut text: Vec<u8> = Vec::new();
    for (i, h) in x.iter().enumerate() {
        let s = (a.str_of)(*h);
        if s == 0 {
            return -1;
        }
        let Some(part) = utf8(a, s) else { return -1 };
        if i > 0 {
            text.push(b'|');
        }
        text.extend_from_slice(part);
    }
    put(out, (a.str_new)(text.as_ptr(), text.len()))
});

// Status 0 without writing `*out` (D6: None), for an `obj`, an `opt<i64>` and an `i64` result.
handle_fn!(no_result_obj, 0, |_a, _x, out| {
    let _ = out;
    0
});

handle_fn!(no_result_opt, 0, |_a, _x, out| {
    let _ = out;
    0
});

handle_fn!(no_result_i64, 0, |_a, _x, out| {
    let _ = out;
    0
});

// str_as_utf8 into a PjBuf at a misaligned address: the runtime's write must fail as a SystemError.
handle_fn!(misaligned_out, 1, |a, x, out| {
    let mut space = [0u64; 8];
    let p = (space.as_mut_ptr() as *mut u8).add(1) as *mut PjBuf;
    if (a.str_as_utf8)(x[0], p) != 0 {
        return -1;
    }
    let _ = out;
    err(a, kind::SYSTEM_ERROR, "misaligned_out: the misaligned write succeeded")
});

// str_new with bytes that are not UTF-8.
handle_fn!(str_bad_utf8, 0, |a, _x, out| {
    let bad = [b'a', 0xFFu8, b'b'];
    put(out, (a.str_new)(bad.as_ptr(), bad.len()))
});

// ---- the table -----------------------------------------------------------------------------------------------------

unsafe extern "C" fn free_buf(ptr: *mut u8, cap_bytes: usize, align: usize) {
    if ptr.is_null() || cap_bytes == 0 {
        return;
    }
    if let Ok(layout) = Layout::from_size_align(cap_bytes, align) {
        dealloc(ptr, layout);
    }
}

type Entry = (&'static CStr, &'static CStr, Option<&'static CStr>, PjHandleFn);

const FUNCTIONS: &[Entry] = &[
    (c"rt_none", c"(x:obj)->obj!", None, rt_none as PjHandleFn),
    (c"rt_bool", c"(x:obj)->obj!", Some(c"bool(x) through is_true and bool_new."), rt_bool as PjHandleFn),
    (c"rt_int_i64", c"(x:obj)->obj!", Some(c"x through int_as_i64 and int_from_i64."), rt_int_i64 as PjHandleFn),
    (c"rt_int_u64", c"(x:obj)->obj!", Some(c"x through int_as_u64 and int_from_u64."), rt_int_u64 as PjHandleFn),
    (c"rt_float", c"(x:obj)->obj!", Some(c"x through float_as_f64 and float_new."), rt_float as PjHandleFn),
    (c"rt_str", c"(x:obj)->obj!", Some(c"x through str_as_utf8 and str_new."), rt_str as PjHandleFn),
    (c"rt_bytes", c"(x:obj)->obj!", Some(c"x through bytes_as and bytes_new."), rt_bytes as PjHandleFn),
    (c"type_of", c"(x:obj)->obj!", Some(c"type(x).__name__"), type_of as PjHandleFn),
    (c"repr_str", c"(x:obj)->obj!", Some(c"(repr(x), str(x))"), repr_str as PjHandleFn),
    (c"attr_get", c"(o:obj,name:obj)->obj!", None, attr_get as PjHandleFn),
    (c"attr_set", c"(o:obj,name:obj,value:obj)->obj!", None, attr_set as PjHandleFn),
    (c"call1", c"(f:obj,x:obj)->obj!", Some(c"f(x)"), call1 as PjHandleFn),
    (c"seq_len", c"(s:obj)->obj!", None, seq_len as PjHandleFn),
    (c"seq_item", c"(s:obj,i:obj)->obj!", None, seq_item as PjHandleFn),
    (c"make_list", c"(s:obj)->obj!", None, make_list as PjHandleFn),
    (c"make_tuple", c"(s:obj)->obj!", None, make_tuple as PjHandleFn),
    (c"truth", c"(x:obj)->obj!", Some(c"is_true(x) as an int."), truth as PjHandleFn),
    (c"dup_drop", c"(x:obj)->obj!", None, dup_drop as PjHandleFn),
    (c"global_roundtrip", c"(x:obj)->obj!", None, global_roundtrip as PjHandleFn),
    (c"stash", c"(x:obj,then:obj)->obj!", None, stash as PjHandleFn),
    (c"use_stashed", c"(op:obj)->obj!", None, use_stashed as PjHandleFn),
    (c"raise_kind", c"(kind:obj,msg:obj)->obj!", None, raise_kind as PjHandleFn),
    (c"raise_os", c"(kind:obj,errno:obj,msg:obj)->obj!", None, raise_os as PjHandleFn),
    (c"raise_object", c"(exc:obj)->obj!", None, raise_object as PjHandleFn),
    (c"fetch_and_reraise", c"(f:obj,x:obj)->obj!", None, fetch_and_reraise as PjHandleFn),
    (c"fail_silently", c"()->obj!", None, fail_silently as PjHandleFn),
    (c"ok_with_error", c"()->obj!", None, ok_with_error as PjHandleFn),
    (c"raise_own", c"(msg:obj)->obj!", Some(c"Raises AbiFixError(msg)."), raise_own as PjHandleFn),
    (c"typed_args", c"(a:i64,b:str=\"x\",*,flag:bool=False)->str!", None, typed_args as PjHandleFn),
    (c"no_result_obj", c"()->obj", None, no_result_obj as PjHandleFn),
    (c"no_result_opt", c"()->opt<i64>", None, no_result_opt as PjHandleFn),
    (c"no_result_i64", c"()->i64", None, no_result_i64 as PjHandleFn),
    (c"misaligned_out", c"(x:obj)->obj!", None, misaligned_out as PjHandleFn),
    (c"str_bad_utf8", c"()->obj!", None, str_bad_utf8 as PjHandleFn),
];

/// `pyjvm_abifix2`'s functions.
const FUNCTIONS2: &[Entry] = &[
    (c"rt_int_i64", c"(x:obj)->obj!", None, rt_int_i64 as PjHandleFn),
    (c"type_of", c"(x:obj)->obj!", None, type_of as PjHandleFn),
];

fn function_defs(list: &[Entry]) -> &'static [PjFunctionDef] {
    let functions: Vec<PjFunctionDef> = list
        .iter()
        .map(|(name, sig, doc, f)| PjFunctionDef {
            name: name.as_ptr(),
            signature: sig.as_ptr(),
            doc: doc.map_or(null(), |d| d.as_ptr()),
            flags: FLAG_HANDLE_PATH,
            ptr: *f as *const c_void,
        })
        .collect();
    Box::leak(functions.into_boxed_slice())
}

fn build_def() -> *const PjModuleDef {
    let functions = function_defs(FUNCTIONS);
    let exceptions: &'static [PjExceptionDef] = Box::leak(Box::new([PjExceptionDef {
        name: c"AbiFixError".as_ptr(),
        base: kind::VALUE_ERROR,
        doc: c"Raised by raise_own.".as_ptr(),
        id_slot: ERROR_ID.as_ptr(),
    }]));
    let def: &'static PjModuleDef = Box::leak(Box::new(PjModuleDef {
        abi_major: ABI_MAJOR,
        abi_minor: ABI_MINOR,
        name: c"pyjvm_abifix".as_ptr(),
        doc: c"Test fixture of the pyJVM extension ABI v0.1.".as_ptr(),
        version: VERSION.as_ptr() as *const c_char,
        n_functions: functions.len(),
        functions: functions.as_ptr(),
        n_exceptions: exceptions.len(),
        exceptions: exceptions.as_ptr(),
        free_buf,
    }));
    def
}

/// The init symbol. With a null `api` it only returns the table (the build tool reads it so); otherwise it keeps
/// the API pointer first.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ext_init_pyjvm_abifix(api: *const PjApi) -> *const PjModuleDef {
    INIT_CALLS.fetch_add(1, Ordering::SeqCst);
    if !api.is_null() {
        let a = &*api;
        if a.abi_major != ABI_MAJOR || a.size < size_of::<PjApi>() {
            return null();
        }
        API.store(api as *mut PjApi, Ordering::Release);
        match std::env::var("PYJVM_ABIFIX_FAIL_INIT").as_deref() {
            Ok("error") => {
                err(a, kind::RUNTIME_ERROR, "pyjvm_abifix: initialisation failed on request");
                return null();
            }
            Ok("silent") => return null(),
            Ok("pending") => {
                err(a, kind::RUNTIME_ERROR, "pyjvm_abifix: an error left pending on request");
            }
            Ok("misaligned") => {
                let def = *DEF.get_or_init(|| build_def() as usize);
                return (def + 1) as *const PjModuleDef;
            }
            _ => {}
        }
    }
    *DEF.get_or_init(|| build_def() as usize) as *const PjModuleDef
}

static DEF2: OnceLock<usize> = OnceLock::new();

/// The init symbol of `pyjvm_abifix2` (see the crate doc).
#[no_mangle]
pub unsafe extern "C" fn pyjvm_ext_init_pyjvm_abifix2(api: *const PjApi) -> *const PjModuleDef {
    INIT_CALLS.fetch_add(1, Ordering::SeqCst);
    if !api.is_null() {
        let a = &*api;
        if a.abi_major != ABI_MAJOR || a.size < size_of::<PjApi>() {
            return null();
        }
        API.store(api as *mut PjApi, Ordering::Release);
    }
    *DEF2.get_or_init(|| {
        let functions = function_defs(FUNCTIONS2);
        let def: &'static PjModuleDef = Box::leak(Box::new(PjModuleDef {
            abi_major: ABI_MAJOR,
            abi_minor: ABI_MINOR,
            name: c"pyjvm_abifix2".as_ptr(),
            doc: null(),
            version: VERSION.as_ptr() as *const c_char,
            n_functions: functions.len(),
            functions: functions.as_ptr(),
            n_exceptions: 0,
            exceptions: null(),
            free_buf,
        }));
        def as *const PjModuleDef as usize
    }) as *const PjModuleDef
}

/// Test hook: writes up to `n` sizes (`PjApi`, `PjModuleDef`, `PjFunctionDef`, `PjExceptionDef`, `PjBuf`) to `out`
/// and returns how many there are.
#[no_mangle]
pub unsafe extern "C" fn pyjvm_abifix_sizes(out: *mut usize, n: usize) -> usize {
    let sizes = [
        size_of::<PjApi>(),
        size_of::<PjModuleDef>(),
        size_of::<PjFunctionDef>(),
        size_of::<PjExceptionDef>(),
        size_of::<PjBuf>(),
    ];
    if !out.is_null() {
        for (i, s) in sizes.iter().enumerate().take(n) {
            *out.add(i) = *s;
        }
    }
    sizes.len()
}

/// Test hook: how many times the init symbol ran in this process.
#[no_mangle]
pub extern "C" fn pyjvm_abifix_init_calls() -> u64 {
    INIT_CALLS.load(Ordering::SeqCst)
}
