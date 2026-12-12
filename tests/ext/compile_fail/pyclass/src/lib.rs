// SPDX-License-Identifier: GPL-3.0-or-later
//! A class: pyjvm 0.1 has none, so `#[pyclass]` is a compile error.

use pyjvm::prelude::*;

#[pyclass]
struct Counter {
    n: i64,
}

#[pyfunction]
fn one() -> i64 {
    1
}

#[pymodule]
fn with_class(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(one, m)?)?;
    Ok(())
}
