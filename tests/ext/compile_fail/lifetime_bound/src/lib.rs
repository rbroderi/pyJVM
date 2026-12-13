// SPDX-License-Identifier: GPL-3.0-or-later
//! A lifetime parameter bounded by `'static` would let the function keep the call's argument: a compile error.

use std::sync::Mutex;

use pyjvm::prelude::*;

static KEPT: Mutex<Vec<&'static [u8]>> = Mutex::new(Vec::new());

#[pyfunction]
fn keep_b<'a: 'static>(b: &'a [u8]) -> usize {
    KEPT.lock().unwrap().push(b);
    b.len()
}

#[pymodule]
fn lifetime_bound(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(keep_b, m)?)?;
    Ok(())
}
