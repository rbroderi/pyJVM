// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! Python's built-in exception types, one per kind of ABI 0.1 (design D5): `PyValueError::new_err("...")` is a
//! `PyErr` that raises `ValueError("...")`. These are also the bases [`crate::create_exception!`] accepts.

use crate::__private::{ExcType, PyBuiltinException};
use crate::{PyErr, PyTypeInfo};
use pyjvm_sys::kind;

macro_rules! builtin_exceptions {
    ($($name:ident = $kind:ident, $py:literal;)*) => {
        $(
            #[doc = concat!("Python's built-in `", $py, "`.")]
            pub struct $name {
                _private: (),
            }

            impl $name {
                #[doc = concat!("A `", $py, "` with the message `msg`.")]
                pub fn new_err(msg: impl Into<String>) -> PyErr {
                    PyErr::new::<$name>(msg)
                }
            }

            impl PyTypeInfo for $name {
                fn __pyjvm_type() -> ExcType {
                    ExcType::Builtin(kind::$kind)
                }
            }

            impl PyBuiltinException for $name {
                const KIND: u32 = kind::$kind;
            }
        )*

        /// The Python name of a built-in kind (1 to 31).
        pub(crate) fn builtin_name(k: u32) -> &'static str {
            match k {
                $(kind::$kind => $py,)*
                _ => "SystemError",
            }
        }
    };
}

builtin_exceptions! {
    PyBaseException = BASE_EXCEPTION, "BaseException";
    PyException = EXCEPTION, "Exception";
    PyTypeError = TYPE_ERROR, "TypeError";
    PyValueError = VALUE_ERROR, "ValueError";
    PyOverflowError = OVERFLOW_ERROR, "OverflowError";
    PyZeroDivisionError = ZERO_DIVISION_ERROR, "ZeroDivisionError";
    PyArithmeticError = ARITHMETIC_ERROR, "ArithmeticError";
    PyRuntimeError = RUNTIME_ERROR, "RuntimeError";
    PyNotImplementedError = NOT_IMPLEMENTED_ERROR, "NotImplementedError";
    PyKeyError = KEY_ERROR, "KeyError";
    PyIndexError = INDEX_ERROR, "IndexError";
    PyLookupError = LOOKUP_ERROR, "LookupError";
    PyAttributeError = ATTRIBUTE_ERROR, "AttributeError";
    PyNameError = NAME_ERROR, "NameError";
    PyAssertionError = ASSERTION_ERROR, "AssertionError";
    PyBufferError = BUFFER_ERROR, "BufferError";
    PyEOFError = EOF_ERROR, "EOFError";
    PyImportError = IMPORT_ERROR, "ImportError";
    PyMemoryError = MEMORY_ERROR, "MemoryError";
    PyStopIteration = STOP_ITERATION, "StopIteration";
    PyOSError = OS_ERROR, "OSError";
    PyFileNotFoundError = FILE_NOT_FOUND_ERROR, "FileNotFoundError";
    PyFileExistsError = FILE_EXISTS_ERROR, "FileExistsError";
    PyPermissionError = PERMISSION_ERROR, "PermissionError";
    PyTimeoutError = TIMEOUT_ERROR, "TimeoutError";
    PyInterruptedError = INTERRUPTED_ERROR, "InterruptedError";
    PyIsADirectoryError = IS_A_DIRECTORY_ERROR, "IsADirectoryError";
    PyNotADirectoryError = NOT_A_DIRECTORY_ERROR, "NotADirectoryError";
    PyBrokenPipeError = BROKEN_PIPE_ERROR, "BrokenPipeError";
    PyConnectionError = CONNECTION_ERROR, "ConnectionError";
    PySystemError = SYSTEM_ERROR, "SystemError";
}
