// SPDX-License-Identifier: GPL-3.0-or-later
//! A default that is not a literal (a constant): a compile error at the default.

use pyjvm::prelude::*;

const LIMIT: i64 = 10;

#[pyfunction]
#[pyjvm(signature = (x, limit = LIMIT))]
fn clamp(x: i64, limit: i64) -> i64 {
    x.min(limit)
}

#[pymodule]
fn non_literal_default(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(clamp, m)?)?;
    Ok(())
}
