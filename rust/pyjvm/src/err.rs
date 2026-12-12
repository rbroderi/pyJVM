// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! `PyErr`: a Python exception not raised yet. A `#[pyfunction]` that returns `Err(e)` hands `e` to the runtime as
//! the pending error (`err_set` / `err_set_os` of design D5) and returns status -1.

use crate::__private::{api, ExcType};
use crate::exceptions::builtin_name;
use crate::PyTypeInfo;
use pyjvm_sys::kind;
use std::fmt;

/// The result of a function that can raise a Python exception.
pub type PyResult<T> = Result<T, PyErr>;

/// A Python exception: its type and message (and, for an `OSError` from an [`std::io::Error`], the errno).
#[derive(Clone)]
pub struct PyErr {
    state: State,
}

#[derive(Clone)]
enum State {
    Raise { ty: ExcType, msg: String },
    Os { kind: u32, errno: i32, msg: String },
}

impl PyErr {
    /// The exception type `E` (a built-in `Py*Error` or a `create_exception!` type) with the message `msg`.
    pub fn new<E: PyTypeInfo>(msg: impl Into<String>) -> PyErr {
        PyErr { state: State::Raise { ty: E::__pyjvm_type(), msg: msg.into() } }
    }

    pub(crate) fn kind(k: u32, msg: impl Into<String>) -> PyErr {
        PyErr { state: State::Raise { ty: ExcType::Builtin(k), msg: msg.into() } }
    }

    /// The Python name of the exception type: `ValueError`, `FastMathError`, ...
    pub fn type_name(&self) -> &'static str {
        match &self.state {
            State::Raise { ty: ExcType::Builtin(k), .. } | State::Os { kind: k, .. } => builtin_name(*k),
            State::Raise { ty: ExcType::Module(slot), .. } => slot.name,
        }
    }

    /// The message.
    pub fn message(&self) -> &str {
        match &self.state {
            State::Raise { msg, .. } | State::Os { msg, .. } => msg,
        }
    }

    /// Makes this the pending error of the current extension call. Without the runtime's API table (the init symbol
    /// was called with a null API) nothing can be set; the caller then returns -1 without an error, which the runtime
    /// reports as a SystemError (design D5).
    pub(crate) fn restore(self) {
        let Some(a) = api() else { return };
        // SAFETY: `a` is the runtime's table (design D5), valid for the life of the process; each message is passed
        // as a pointer and length of UTF-8 bytes that live across the call.
        unsafe {
            match self.state {
                State::Raise { ty: ExcType::Builtin(k), msg } => (a.err_set)(k, msg.as_ptr(), msg.len()),
                State::Raise { ty: ExcType::Module(slot), msg } => {
                    // The runtime writes the id through `id_slot` when it imports the module; 0 means this exception
                    // type is not in the module's table.
                    let id = slot.id();
                    if id == 0 {
                        let text = format!(
                            "exception {}.{} was raised but its module does not have it: add it in the #[pymodule] \
                             function with m.add(\"{}\", m.py().get_type::<{}>())",
                            slot.module, slot.name, slot.name, slot.name
                        );
                        (a.err_set)(kind::SYSTEM_ERROR, text.as_ptr(), text.len());
                    } else {
                        (a.err_set)(id, msg.as_ptr(), msg.len());
                    }
                }
                State::Os { kind, errno, msg } => (a.err_set_os)(kind, errno, msg.as_ptr(), msg.len()),
            }
        }
    }
}

impl fmt::Display for PyErr {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match &self.state {
            State::Os { errno, msg, .. } => write!(f, "{}: [Errno {errno}] {msg}", self.type_name()),
            State::Raise { msg, .. } => write!(f, "{}: {msg}", self.type_name()),
        }
    }
}

impl fmt::Debug for PyErr {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "PyErr({self})")
    }
}

impl std::error::Error for PyErr {}

/// The `OSError` subclass for an `io::ErrorKind`: kinds 22-30 of design D5, else 21 (`OSError`).
fn os_kind(k: std::io::ErrorKind) -> u32 {
    use std::io::ErrorKind as K;
    match k {
        K::NotFound => kind::FILE_NOT_FOUND_ERROR,
        K::AlreadyExists => kind::FILE_EXISTS_ERROR,
        K::PermissionDenied => kind::PERMISSION_ERROR,
        K::TimedOut => kind::TIMEOUT_ERROR,
        K::Interrupted => kind::INTERRUPTED_ERROR,
        K::IsADirectory => kind::IS_A_DIRECTORY_ERROR,
        K::NotADirectory => kind::NOT_A_DIRECTORY_ERROR,
        K::BrokenPipe => kind::BROKEN_PIPE_ERROR,
        K::ConnectionRefused | K::ConnectionReset | K::ConnectionAborted => kind::CONNECTION_ERROR,
        _ => kind::OS_ERROR,
    }
}

/// The errno of an OS error code. On POSIX systems the code is the errno. On Windows it is a Win32 error, mapped as
/// CPython's `winerror_to_errno` maps the common ones (Winsock codes are their own errno there); others are `EINVAL`.
fn errno_of(code: i32) -> i32 {
    if cfg!(windows) {
        match code {
            2 | 3 | 15 | 53 | 67 | 123 | 161 | 206 => 2, // ENOENT
            5 | 19 | 32 | 33 | 82 => 13,                  // EACCES
            6 => 9,                                       // EBADF
            8 | 14 => 12,                                 // ENOMEM
            17 => 18,                                     // EXDEV
            80 | 183 => 17,                               // EEXIST
            109 | 232 => 32,                              // EPIPE
            112 => 28,                                    // ENOSPC
            145 => 41,                                    // ENOTEMPTY
            10000..=11999 => code,
            _ => 22, // EINVAL
        }
    } else {
        code
    }
}

impl From<std::io::Error> for PyErr {
    /// An OS error becomes `<OSError subclass>(errno, message)` through `err_set_os` (the message is the system's
    /// text, without Rust's ` (os error N)`); an error with no OS code becomes `<OSError subclass>(message)`.
    fn from(e: std::io::Error) -> PyErr {
        let kind = os_kind(e.kind());
        let text = e.to_string();
        match e.raw_os_error() {
            Some(code) => {
                let suffix = format!(" (os error {code})");
                let msg = text.strip_suffix(&suffix).unwrap_or(&text).to_string();
                PyErr { state: State::Os { kind, errno: errno_of(code), msg } }
            }
            None => PyErr::kind(kind, text),
        }
    }
}

impl From<std::num::ParseIntError> for PyErr {
    /// `ValueError` with Rust's message.
    fn from(e: std::num::ParseIntError) -> PyErr {
        PyErr::kind(kind::VALUE_ERROR, e.to_string())
    }
}

impl From<std::num::ParseFloatError> for PyErr {
    /// `ValueError` with Rust's message.
    fn from(e: std::num::ParseFloatError) -> PyErr {
        PyErr::kind(kind::VALUE_ERROR, e.to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::exceptions::PyValueError;
    use std::io;

    #[test]
    fn io_errors_map_to_their_kinds() {
        // 2 is ENOENT on POSIX and ERROR_FILE_NOT_FOUND on Windows
        let e = PyErr::from(io::Error::from_raw_os_error(2));
        assert_eq!(e.type_name(), "FileNotFoundError");
        match &e.state {
            State::Os { kind, errno, msg } => {
                assert_eq!((*kind, *errno), (22, 2));
                assert!(!msg.contains("os error"), "{msg}");
            }
            _ => panic!("not an OS error"),
        }
        let e = PyErr::from(io::Error::new(io::ErrorKind::AlreadyExists, "made up"));
        assert_eq!((e.type_name(), e.message()), ("FileExistsError", "made up"));
        let e = PyErr::from(io::Error::new(io::ErrorKind::Other, "other"));
        assert_eq!(e.type_name(), "OSError");
        assert_eq!(PyErr::from(io::Error::from(io::ErrorKind::BrokenPipe)).type_name(), "BrokenPipeError");
        assert_eq!(PyErr::from(io::Error::from(io::ErrorKind::ConnectionReset)).type_name(), "ConnectionError");
    }

    #[test]
    fn parse_errors_are_value_errors() {
        let e = PyErr::from("x".parse::<i64>().unwrap_err());
        assert_eq!((e.type_name(), e.message()), ("ValueError", "invalid digit found in string"));
        let e = PyErr::from("x".parse::<f64>().unwrap_err());
        assert_eq!(e.type_name(), "ValueError");
        assert_eq!(PyValueError::new_err("m").to_string(), "ValueError: m");
    }
}
