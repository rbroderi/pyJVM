// SPDX-License-Identifier: GPL-3.0-or-later
//! The `fastmath` sample of NATIVE_EXTENSIONS_PLAN.md ("Functions and a module"): its three functions as written there,
//! a local `crc32fast` (no download), and a module exception, `checked_div` and `read_len` (ticket Q2 E5).

use pyjvm::prelude::*;

/// Greatest common divisor of two integers.
#[pyfunction]
fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 { a.abs() } else { gcd(b, a % b) }
}

#[pyfunction]
#[pyjvm(signature = (xs, *, strict = false))]
fn mean(xs: Vec<f64>, strict: bool) -> PyResult<f64> {
    if xs.is_empty() {
        return if strict { Err(PyValueError::new_err("mean of empty sequence")) } else { Ok(0.0) };
    }
    Ok(xs.iter().sum::<f64>() / xs.len() as f64)
}

/// CRC-32 of any bytes-like object. Runs on the direct path: no handles, no callbacks.
#[pyfunction]
fn crc32(data: &[u8]) -> u32 {
    crc32fast::hash(data)
}

/// The CRC-32 of zlib and PNG (reflected polynomial 0xEDB88320), table-driven.
mod crc32fast {
    const TABLE: [u32; 256] = {
        let mut table = [0u32; 256];
        let mut i = 0;
        while i < 256 {
            let mut c = i as u32;
            let mut k = 0;
            while k < 8 {
                c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
                k += 1;
            }
            table[i] = c;
            i += 1;
        }
        table
    };

    pub fn hash(data: &[u8]) -> u32 {
        let mut crc = !0u32;
        for &b in data {
            crc = TABLE[((crc ^ b as u32) & 0xFF) as usize] ^ (crc >> 8);
        }
        !crc
    }
}

create_exception!(fastmath, FastMathError, PyValueError);

/// a / b rounded toward zero, as Rust's i64 division; FastMathError for a zero divisor.
#[pyfunction]
fn checked_div(a: i64, b: i64) -> PyResult<i64> {
    if b == 0 {
        return Err(FastMathError::new_err("division by zero"));
    }
    a.checked_div(b).ok_or_else(|| PyOverflowError::new_err("checked_div overflows i64"))
}

/// The size in bytes of the file at `path`.
#[pyfunction]
fn read_len(path: &str) -> PyResult<u64> {
    Ok(std::fs::metadata(path)?.len())
}

#[pymodule]
fn fastmath(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(gcd, m)?)?;
    m.add_function(wrap_pyfunction!(mean, m)?)?;
    m.add_function(wrap_pyfunction!(crc32, m)?)?;
    m.add_function(wrap_pyfunction!(checked_div, m)?)?;
    m.add_function(wrap_pyfunction!(read_len, m)?)?;
    m.add("FastMathError", m.py().get_type::<FastMathError>())?;
    Ok(())
}
