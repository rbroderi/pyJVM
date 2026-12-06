// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The helper library of pyJVM's `_ctypes` (skeleton: ticket 3 fills in the libffi calls).

/// The ABI version of this helper; the runtime refuses a helper whose answer differs from its own.
#[no_mangle]
pub extern "C" fn pyjvm_ffi_abi() -> u32 {
    1
}
