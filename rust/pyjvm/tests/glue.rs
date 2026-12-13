// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The generated glue, driven as the runtime drives it (design D6), against a fake API table that records the
//! errors set. One test function: the API pointer and the exception ids are process statics.

use core::ffi::{c_void, CStr};
use pyjvm::__private::{PjApi, PjBuf, PjModuleDef};
use pyjvm::prelude::*;
use pyjvm_sys::PjHandle;
use std::sync::Mutex;

/// Doubles each element.
///
/// Second line.
#[pyfunction]
fn twice(xs: Vec<f64>) -> Vec<f64> {
    xs.iter().map(|x| 2.0 * x).collect()
}

#[pyfunction]
#[pyjvm(signature = (s, n = None, /, *, loud = false))]
fn shout(s: Option<&str>, n: Option<u8>, loud: bool) -> Option<String> {
    let s = s?;
    let t = s.repeat(n.unwrap_or(1) as usize);
    Some(if loud { t.to_uppercase() } else { t })
}

#[pyfunction(name = "len_")]
fn length(data: &[u8], scale: f32) -> PyResult<u64> {
    if scale < 0.0 {
        return Err(PyValueError::new_err("negative scale"));
    }
    Ok((data.len() as f32 * scale) as u64)
}

#[pyfunction]
#[pyjvm(signature = (x = 3, y = 0.5, z = "a\u{e9}\"", w = true))]
fn defaults(x: i16, y: f64, z: String, w: bool) -> bool {
    let _ = (x, y, z);
    !w
}

#[pyfunction]
fn ids(xs: Vec<u32>) -> PyResult<Option<Vec<u32>>> {
    if xs.is_empty() {
        return Err(GlueError::new_err("empty"));
    }
    Ok(if xs[0] == 0 { None } else { Some(xs) })
}

#[pyfunction]
fn unit(b: Vec<u8>) -> PyResult<()> {
    Err(std::io::Error::new(std::io::ErrorKind::NotFound, format!("{} bytes", b.len())).into())
}

#[pyfunction]
fn boom(n: i32) -> i32 {
    if n > 0 {
        panic!("boom");
    }
    n
}

#[pyfunction]
fn orphan() -> PyResult<()> {
    Err(Unadded::new_err("never added"))
}

create_exception!(glue, GlueError, PyValueError, "A glue error.");
create_exception!(glue, Unadded, PyRuntimeError);

/// The glue test module.
#[pymodule]
fn glue(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(twice, m)?)?;
    m.add_function(wrap_pyfunction!(shout, m)?)?;
    m.add_function(wrap_pyfunction!(length, m)?)?;
    m.add_function(wrap_pyfunction!(defaults, m)?)?;
    m.add_function(wrap_pyfunction!(ids, m)?)?;
    m.add_function(wrap_pyfunction!(unit, m)?)?;
    m.add_function(wrap_pyfunction!(orphan, m)?)?;
    m.add_function(wrap_pyfunction!(boom, m)?)?;
    assert!(m.add_function(wrap_pyfunction!(twice, m)?).is_err(), "a second `twice`");
    m.add("GlueError", m.py().get_type::<GlueError>())?;
    assert!(m.add("Other", m.py().get_type::<Unadded>()).is_err(), "added under another name");
    assert!(m.add("ValueError", m.py().get_type::<PyValueError>()).is_err(), "a built-in type");
    Ok(())
}

#[pymodule]
#[pyjvm(name = "broken")]
fn broken_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let _ = m;
    Err(PyRuntimeError::new_err("init failed"))
}

#[pymodule]
#[pyjvm(name = "panics")]
fn panics_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let _ = m;
    panic!("module function panics");
}

// ---- the fake runtime -----------------------------------------------------------------------------------------------

#[derive(Debug, PartialEq)]
enum Set {
    Err(u32, String),
    Os(u32, i32, String),
}

static SET: Mutex<Vec<Set>> = Mutex::new(Vec::new());

unsafe fn text(msg: *const u8, len: usize) -> String {
    String::from_utf8(unsafe { std::slice::from_raw_parts(msg, len) }.to_vec()).unwrap()
}

unsafe extern "C" fn err_set(kind: u32, msg: *const u8, len: usize) {
    SET.lock().unwrap().push(Set::Err(kind, unsafe { text(msg, len) }));
}

unsafe extern "C" fn err_set_os(kind: u32, errno: i32, msg: *const u8, len: usize) {
    SET.lock().unwrap().push(Set::Os(kind, errno, unsafe { text(msg, len) }));
}

fn take() -> Vec<Set> {
    std::mem::take(&mut *SET.lock().unwrap())
}

macro_rules! unused {
    ($($name:ident($($a:ty),*) -> $r:ty;)*) => {
        $(unsafe extern "C" fn $name($(_: $a),*) -> $r { panic!(concat!(stringify!($name), " called")) })*
    };
}

unused! {
    err_set_object(PjHandle) -> i32;
    err_occurred() -> i32;
    err_fetch() -> PjHandle;
    err_clear() -> ();
    handle_dup(PjHandle) -> PjHandle;
    handle_drop(PjHandle) -> ();
    global_new(PjHandle) -> PjHandle;
    global_drop(PjHandle) -> ();
    none() -> PjHandle;
    bool_new(u8) -> PjHandle;
    int_from_i64(i64) -> PjHandle;
    int_from_u64(u64) -> PjHandle;
    float_new(f64) -> PjHandle;
    str_new(*const u8, usize) -> PjHandle;
    bytes_new(*const u8, usize) -> PjHandle;
    int_as_i64(PjHandle, *mut i64) -> i32;
    int_as_u64(PjHandle, *mut u64) -> i32;
    float_as_f64(PjHandle, *mut f64) -> i32;
    is_true(PjHandle) -> i32;
    str_as_utf8(PjHandle, *mut PjBuf) -> i32;
    bytes_as(PjHandle, *mut PjBuf) -> i32;
    type_name(PjHandle, *mut PjBuf) -> i32;
    repr_of(PjHandle) -> PjHandle;
    str_of(PjHandle) -> PjHandle;
    getattr(PjHandle, *const u8, usize) -> PjHandle;
    setattr(PjHandle, *const u8, usize, PjHandle) -> i32;
    call(PjHandle, *const PjHandle, usize) -> PjHandle;
    len(PjHandle, *mut usize) -> i32;
    getitem_index(PjHandle, isize) -> PjHandle;
    list_new() -> PjHandle;
    list_append(PjHandle, PjHandle) -> i32;
    tuple_new(*const PjHandle, usize) -> PjHandle;
}

static API: PjApi = PjApi {
    size: core::mem::size_of::<PjApi>(),
    abi_major: 0,
    abi_minor: 1,
    err_set,
    err_set_os,
    err_set_object,
    err_occurred,
    err_fetch,
    err_clear,
    handle_dup,
    handle_drop,
    global_new,
    global_drop,
    none,
    bool_new,
    int_from_i64,
    int_from_u64,
    float_new,
    str_new,
    bytes_new,
    int_as_i64,
    int_as_u64,
    float_as_f64,
    is_true,
    str_as_utf8,
    bytes_as,
    type_name,
    repr_of,
    str_of,
    getattr,
    setattr,
    call,
    len,
    getitem_index,
    list_new,
    list_append,
    tuple_new,
};

unsafe fn c(p: *const core::ffi::c_char) -> Option<String> {
    (!p.is_null()).then(|| unsafe { CStr::from_ptr(p) }.to_str().unwrap().to_string())
}

/// The function `name` of the table, transmuted to the direct-path type `F`.
unsafe fn func<F: Copy>(def: &PjModuleDef, name: &str) -> F {
    let fs = unsafe { std::slice::from_raw_parts(def.functions, def.n_functions) };
    let f = fs.iter().find(|f| unsafe { c(f.name) }.as_deref() == Some(name)).expect(name);
    assert_eq!(f.flags, 0);
    assert_eq!(core::mem::size_of::<F>(), core::mem::size_of::<*const c_void>());
    unsafe { core::mem::transmute_copy::<*const c_void, F>(&f.ptr) }
}

/// Copies an out buffer as the runtime does and frees it through the module's `free_buf`.
unsafe fn take_buf<T: Copy>(def: &PjModuleDef, b: PjBuf) -> Vec<T> {
    let v = if b.len == 0 { Vec::new() } else { unsafe { std::slice::from_raw_parts(b.ptr as *const T, b.len) }.to_vec() };
    if b.cap != 0 {
        unsafe { (def.free_buf)(b.ptr, b.cap * core::mem::size_of::<T>(), core::mem::align_of::<T>()) };
    }
    v
}

const EMPTY: PjBuf = PjBuf { ptr: core::ptr::null_mut(), len: 0, cap: 0 };

#[test]
fn the_glue_as_the_runtime_calls_it() {
    unsafe {
        // the build tool's read: no API table; the table is built once
        let def = &*pyjvm_ext_init_glue(core::ptr::null());
        assert_eq!(pyjvm_ext_init_glue(core::ptr::null()), def as *const PjModuleDef);
        assert_eq!((def.abi_major, def.abi_minor), (0, 1));
        assert_eq!(c(def.name).unwrap(), "glue");
        assert_eq!(c(def.doc).unwrap(), "The glue test module.");
        assert_eq!(c(def.version).unwrap(), env!("CARGO_PKG_VERSION"));
        let fs = std::slice::from_raw_parts(def.functions, def.n_functions);
        let table: Vec<(String, String, Option<String>)> =
            fs.iter().map(|f| (c(f.name).unwrap(), c(f.signature).unwrap(), c(f.doc))).collect();
        let doc = Some("Doubles each element.\n\nSecond line.".to_string());
        assert_eq!(
            table,
            [
                ("twice".into(), "(xs:vec<f64>)->vec<f64>".into(), doc),
                ("shout".into(), "(s:opt<str>,n:opt<u8>=None,/,*,loud:bool=False)->opt<str>".into(), None),
                ("len_".into(), "(data:bytes,scale:f32)->u64!".into(), None),
                ("defaults".into(), concat!("(x:i16=3,y:f64=0.5,z:str=\"a", "\x5cu00e9", "\x5c\"\",w:bool=True)->bool").into(), None),
                ("ids".into(), "(xs:vec<u32>)->opt<vec<u32>>!".into(), None),
                ("unit".into(), "(b:bytes)->unit!".into(), None),
                ("orphan".into(), "()->unit!".into(), None),
                ("boom".into(), "(n:i32)->i32".into(), None),
            ]
        );
        let xs = std::slice::from_raw_parts(def.exceptions, def.n_exceptions);
        assert_eq!(xs.len(), 1);
        assert_eq!((c(xs[0].name).unwrap(), xs[0].base, c(xs[0].doc)), ("GlueError".into(), 4, Some("A glue error.".into())));

        // errors before the runtime's table: nothing can be set, status -1
        let orphan: unsafe extern "C" fn() -> i32 = func(def, "orphan");
        assert_eq!(orphan(), -1);
        assert_eq!(take(), []);

        // the runtime's import: a table, the exception id written
        assert_eq!(pyjvm_ext_init_glue(&API), def as *const PjModuleDef);
        *xs[0].id_slot = 4096;

        let twice: unsafe extern "C" fn(*const f64, usize, *mut PjBuf) -> i32 = func(def, "twice");
        let mut out = EMPTY;
        let input = [1.0f64, -2.5];
        assert_eq!(twice(input.as_ptr(), 2, &mut out), 0);
        assert_eq!(take_buf::<f64>(def, out), [2.0, -5.0]);
        // a zero-length vector: any pointer, never read
        assert_eq!(twice(core::ptr::null(), 0, &mut out), 0);
        assert_eq!(take_buf::<f64>(def, out), Vec::<f64>::new());
        assert_eq!(twice(8usize as *const f64, 0, &mut out), 0);
        assert_eq!(take_buf::<f64>(def, out), Vec::<f64>::new());
        // a null pointer with a length: SystemError
        assert_eq!(twice(core::ptr::null(), 3, &mut out), -1);
        assert!(matches!(&take()[..], [Set::Err(31, m)] if m.contains("'xs'")));

        type Shout = unsafe extern "C" fn(u8, *const u8, usize, u8, u8, u8, *mut u8, *mut PjBuf) -> i32;
        let shout: Shout = func(def, "shout");
        let mut present = 9u8;
        let mut out = EMPTY;
        assert_eq!(shout(1, b"ab".as_ptr(), 2, 1, 3, 1, &mut present, &mut out), 0);
        assert_eq!((present, String::from_utf8(take_buf::<u8>(def, out)).unwrap()), (1, "ABABAB".into()));
        assert_eq!(shout(1, b"".as_ptr(), 0, 0, 0, 0, &mut present, &mut out), 0);
        assert_eq!((present, take_buf::<u8>(def, out)), (1, vec![]));
        // absent: null pointer, length 0; result None writes present 0 and an empty buffer
        out = PjBuf { ptr: 1usize as *mut u8, len: 5, cap: 5 };
        assert_eq!(shout(0, core::ptr::null(), 0, 0, 0, 0, &mut present, &mut out), 0);
        assert_eq!((present, out.ptr.is_null(), out.len, out.cap), (0, true, 0, 0));

        let len_: unsafe extern "C" fn(*const u8, usize, f32, *mut u64) -> i32 = func(def, "len_");
        let mut n = 0u64;
        assert_eq!(len_(b"hello".as_ptr(), 5, 2.0, &mut n), 0);
        assert_eq!(n, 10);
        assert_eq!(len_(b"hello".as_ptr(), 5, -1.0, &mut n), -1);
        assert_eq!(take(), [Set::Err(4, "negative scale".into())]);

        let defaults: unsafe extern "C" fn(i16, f64, *const u8, usize, u8, *mut u8) -> i32 = func(def, "defaults");
        let mut b = 7u8;
        assert_eq!(defaults(1, 1.0, b"z".as_ptr(), 1, 1, &mut b), 0);
        assert_eq!(b, 0);
        assert_eq!(defaults(1, 1.0, b"z".as_ptr(), 1, 0, &mut b), 0);
        assert_eq!(b, 1);

        let ids: unsafe extern "C" fn(*const u32, usize, *mut u8, *mut PjBuf) -> i32 = func(def, "ids");
        let mut out = EMPTY;
        let v = [5u32, 6, 7];
        assert_eq!(ids(v.as_ptr(), 3, &mut present, &mut out), 0);
        assert_eq!((present, take_buf::<u32>(def, out)), (1, vec![5, 6, 7]));
        assert_eq!(ids(v.as_ptr(), 0, &mut present, &mut out), -1);
        assert_eq!(take(), [Set::Err(4096, "empty".into())]);
        // a misaligned pointer: SystemError, nothing read
        assert_eq!(ids((v.as_ptr() as *const u8).add(1) as *const u32, 1, &mut present, &mut out), -1);
        assert!(matches!(&take()[..], [Set::Err(31, _)]));

        let unit: unsafe extern "C" fn(*const u8, usize) -> i32 = func(def, "unit");
        assert_eq!(unit(b"abc".as_ptr(), 3), -1);
        assert_eq!(take(), [Set::Err(22, "3 bytes".into())]);

        // a panic: SystemError, no unwinding into the caller
        let boom: unsafe extern "C" fn(i32, *mut i32) -> i32 = func(def, "boom");
        let mut r = 0i32;
        assert_eq!(boom(-4, &mut r), 0);
        assert_eq!(r, -4);
        assert_eq!(boom(1, &mut r), -1);
        assert_eq!(take(), [Set::Err(31, "extension function boom panicked".into())]);

        // an exception type that is not in its module's table: SystemError naming m.add
        assert_eq!(orphan(), -1);
        assert!(matches!(&take()[..], [Set::Err(31, m)] if m.contains("glue.Unadded") && m.contains("m.add")));

        // an init that fails: null, its error set (once per call, from the stored result)
        assert!(pyjvm_ext_init_broken(core::ptr::null()).is_null());
        assert_eq!(take(), []);
        assert!(pyjvm_ext_init_broken(&API).is_null());
        assert_eq!(take(), [Set::Err(8, "init failed".into())]);

        // an init that panics: null, SystemError set when there is an API table
        assert!(pyjvm_ext_init_panics(core::ptr::null()).is_null());
        assert_eq!(take(), []);
        assert!(pyjvm_ext_init_panics(&API).is_null());
        assert_eq!(take(), [Set::Err(31, "initialization of panics panicked".into())]);

        // a table of another ABI major: null without an error
        let mut other: PjApi = core::ptr::read(&API);
        other.abi_major = 1;
        assert!(pyjvm_ext_init_glue(&other).is_null());
        assert_eq!(take(), []);
    }
}

#[test]
fn io_errors_with_an_errno_go_through_err_set_os() {
    let e = PyErr::from(std::io::Error::from_raw_os_error(2));
    assert_eq!(e.type_name(), "FileNotFoundError");
    let text = e.to_string();
    assert!(text.starts_with("FileNotFoundError: [Errno 2] ") && !text.contains("os error"), "{text}");
}
