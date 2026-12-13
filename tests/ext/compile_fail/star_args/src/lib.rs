// SPDX-License-Identifier: GPL-3.0-or-later
//! `*args` in a signature: a compile error naming it.

use pyjvm::prelude::*;

#[pyfunction]
#[pyjvm(signature = (*args))]
fn count(args: Vec<i64>) -> usize {
    args.len()
}

#[pymodule]
fn star_args(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(count, m)?)?;
    Ok(())
}
