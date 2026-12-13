// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! Write pyJVM extension modules in Rust (ticket Q2 E5; designs D4-D6, D9, D10 of `work/q2_plan.md`).
//!
//! ```ignore
//! use pyjvm::prelude::*;
//!
//! /// Greatest common divisor of two integers.
//! #[pyfunction]
//! fn gcd(a: i64, b: i64) -> i64 {
//!     if b == 0 { a.abs() } else { gcd(b, a % b) }
//! }
//!
//! #[pymodule]
//! fn fastmath(m: &Bound<'_, PyModule>) -> PyResult<()> {
//!     m.add_function(wrap_pyfunction!(gcd, m)?)?;
//!     Ok(())
//! }
//! ```
//!
//! A `#[pyfunction]` takes and returns native values on the runtime's direct call path (design D6): the runtime
//! converts the Python arguments before the call (table D7), so the function never sees a Python object. Errors are
//! `PyResult<T>`: `Err(PyValueError::new_err("..."))`, a module exception made by [`create_exception!`], or a
//! [`std::io::Error`], [`std::num::ParseIntError`] or [`std::num::ParseFloatError`] through `?`.
//!
//! The crate is built into each extension library (a `cdylib`), so every extension has its own copy of its statics
//! (the runtime's API table pointer, the exception ids): two extensions in one process never share them.
//!
//! What pyjvm 0.1 leaves out (design D10): classes (`#[pyclass]`, `#[pymethods]`), handle-path functions (Python
//! objects as arguments), `*args`/`**kwargs`, values other than exception types in `m.add`, `__doc__` and
//! `__text_signature__` attributes. Each is a compile error that names what is missing.

extern crate self as pyjvm;

mod err;
pub mod exceptions;
mod module;

#[doc(hidden)]
#[path = "private.rs"]
pub mod __private;

pub use err::{PyErr, PyResult};
pub use module::{Bound, ModuleValue, PyCFunction, PyModule, PyType, PyTypeInfo, Python};
pub use pyjvm_macros::{create_exception, pyclass, pyfunction, pymethods, pymodule, wrap_pyfunction};

/// `use pyjvm::prelude::*;` brings in the macros, the module types, `PyResult` and every Python exception type.
pub mod prelude {
    pub use crate::exceptions::*;
    pub use crate::{
        create_exception, pyclass, pyfunction, pymethods, pymodule, wrap_pyfunction, Bound, PyErr, PyModule, PyResult,
        Python,
    };
}
