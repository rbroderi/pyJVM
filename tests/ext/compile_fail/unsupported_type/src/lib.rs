// SPDX-License-Identifier: GPL-3.0-or-later
//! A parameter type pyjvm 0.1 has no conversion for (HashMap): a compile error at the type.

use std::collections::HashMap;

use pyjvm::prelude::*;

#[pyfunction]
fn total(counts: HashMap<String, i64>) -> i64 {
    counts.values().sum()
}

#[pymodule]
fn unsupported_type(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(total, m)?)?;
    Ok(())
}
