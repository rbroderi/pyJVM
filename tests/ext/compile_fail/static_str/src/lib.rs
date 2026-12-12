// SPDX-License-Identifier: GPL-3.0-or-later
//! A `&'static str` parameter would let the function keep the call's argument: a compile error.

use pyjvm::prelude::*;

static mut KEPT: Option<&'static str> = None;

#[pyfunction]
fn keep(s: &'static str) -> usize {
    unsafe { KEPT = Some(s) };
    s.len()
}

#[pymodule]
fn static_str(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(keep, m)?)?;
    Ok(())
}
