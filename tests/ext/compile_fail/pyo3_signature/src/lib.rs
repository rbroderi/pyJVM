// SPDX-License-Identifier: GPL-3.0-or-later
//! PyO3's `#[pyo3(signature = ...)]` spelling: a compile error pointing at `#[pyjvm(...)]`.

use pyjvm::prelude::*;

#[pyfunction]
#[pyo3(signature = (a, b = 1))]
fn add(a: i64, b: i64) -> i64 {
    a + b
}

#[pymodule]
fn pyo3_signature(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(add, m)?)?;
    Ok(())
}
