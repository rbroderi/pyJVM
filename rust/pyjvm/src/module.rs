// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The module a `#[pymodule]` function fills in: `m.add_function(wrap_pyfunction!(f, m)?)?` and
//! `m.add("Name", m.py().get_type::<Name>())?`. Nothing here calls the runtime: the init symbol runs the function
//! without an API table too (the build tool reads the module's table that way, design D5).

use crate::__private::{ExcType, ExceptionSlot, FunctionDef};
use crate::err::PyErr;
use crate::exceptions::builtin_name;
use crate::PyResult;
use pyjvm_sys::kind;
use std::cell::RefCell;
use std::marker::PhantomData;

/// The context token. pyJVM has no GIL; the token scopes what a module function builds to one init call.
#[derive(Clone, Copy)]
pub struct Python<'ctx> {
    _scope: PhantomData<(&'ctx (), *const ())>,
}

impl<'ctx> Python<'ctx> {
    pub(crate) fn assume() -> Python<'ctx> {
        Python { _scope: PhantomData }
    }

    /// The exception type `E`, for `m.add(...)`.
    pub fn get_type<E: PyTypeInfo>(self) -> Bound<'ctx, PyType> {
        Bound { value: PyType { ty: E::__pyjvm_type() }, py: self }
    }
}

/// A value of the current context: in pyjvm 0.1 the module being built, a function for it, or an exception type.
pub struct Bound<'ctx, T> {
    value: T,
    py: Python<'ctx>,
}

impl<'ctx, T> Bound<'ctx, T> {
    pub(crate) fn new(value: T) -> Bound<'ctx, T> {
        Bound { value, py: Python::assume() }
    }

    pub(crate) fn into_inner(self) -> T {
        self.value
    }

    /// The context token.
    pub fn py(&self) -> Python<'ctx> {
        self.py
    }
}

/// An exception type (from [`Python::get_type`]).
pub struct PyType {
    ty: ExcType,
}

/// A `#[pyfunction]` (from `wrap_pyfunction!`).
pub struct PyCFunction {
    pub(crate) def: &'static FunctionDef,
}

/// An extension module being built by its `#[pymodule]` function.
pub struct PyModule {
    name: &'static str,
    state: RefCell<ModuleState>,
}

#[derive(Default)]
pub(crate) struct ModuleState {
    pub(crate) functions: Vec<&'static FunctionDef>,
    pub(crate) exceptions: Vec<&'static ExceptionSlot>,
    names: Vec<String>,
}

impl PyModule {
    pub(crate) fn new(name: &'static str) -> PyModule {
        PyModule { name, state: RefCell::new(ModuleState::default()) }
    }

    pub(crate) fn into_state(self) -> ModuleState {
        self.state.into_inner()
    }
}

/// A type that is a Python exception type: the built-in `Py*Error` types and those of `create_exception!`.
pub trait PyTypeInfo {
    #[doc(hidden)]
    fn __pyjvm_type() -> ExcType;
}

mod sealed {
    pub trait Sealed {}
    impl Sealed for super::Bound<'_, super::PyType> {}
}

/// What `m.add(name, value)` accepts: in pyjvm 0.1, an exception type only.
#[diagnostic::on_unimplemented(
    message = "pyjvm 0.1 can add only exception types to a module: `m.add(\"Name\", m.py().get_type::<Name>())` with \
               `Name` made by `create_exception!`",
    label = "not an exception type"
)]
pub trait ModuleValue<'ctx>: sealed::Sealed {
    #[doc(hidden)]
    fn add_to(self, module: &Bound<'ctx, PyModule>, name: &str) -> PyResult<()>;
}

impl<'ctx> ModuleValue<'ctx> for Bound<'ctx, PyType> {
    fn add_to(self, module: &Bound<'ctx, PyModule>, name: &str) -> PyResult<()> {
        let m = &module.value;
        let slot = match self.value.ty {
            ExcType::Module(slot) => slot,
            ExcType::Builtin(k) => {
                return Err(PyErr::kind(
                    kind::VALUE_ERROR,
                    format!(
                        "module {}: pyjvm 0.1 can add only the module's own exception types (create_exception!), not {}",
                        m.name,
                        builtin_name(k)
                    ),
                ))
            }
        };
        if slot.module != m.name {
            return Err(PyErr::kind(
                kind::VALUE_ERROR,
                format!("exception {}.{} belongs to module {}, not to {}", slot.module, slot.name, slot.module, m.name),
            ));
        }
        if slot.name != name {
            return Err(PyErr::kind(
                kind::VALUE_ERROR,
                format!("module {}: exception {} must be added under its own name, not '{name}'", m.name, slot.name),
            ));
        }
        let mut state = m.state.borrow_mut();
        state.claim(m.name, name)?;
        state.exceptions.push(slot);
        Ok(())
    }
}

impl ModuleState {
    fn claim(&mut self, module: &str, name: &str) -> PyResult<()> {
        if self.names.iter().any(|n| n == name) {
            return Err(PyErr::kind(kind::VALUE_ERROR, format!("module {module} already has an attribute '{name}'")));
        }
        self.names.push(name.to_string());
        Ok(())
    }
}

impl<'ctx> Bound<'ctx, PyModule> {
    /// The module's name.
    pub fn name(&self) -> &str {
        self.value.name
    }

    /// Adds a `#[pyfunction]` (`wrap_pyfunction!(f, m)?`).
    pub fn add_function(&self, f: Bound<'ctx, PyCFunction>) -> PyResult<()> {
        let def = f.value.def;
        let mut state = self.value.state.borrow_mut();
        state.claim(self.value.name, def.py_name())?;
        state.functions.push(def);
        Ok(())
    }

    /// Adds a module attribute; in pyjvm 0.1 the value must be one of this module's exception types.
    pub fn add<V: ModuleValue<'ctx>>(&self, name: &str, value: V) -> PyResult<()> {
        value.add_to(self, name)
    }
}
