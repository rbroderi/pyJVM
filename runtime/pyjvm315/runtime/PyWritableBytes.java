// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * A byte sequence whose bytes can be written in place: {@code bytearray} and the raw memory blocks of {@code _ctypes}
 * ({@link CtypesMem}). A {@link PyMemoryView} over one is writable; {@link IoUtil#fill} ({@code readinto}) writes into one.
 */
interface PyWritableBytes extends PyByteSequence {
    /** Stores {@code value} (0..255) at byte {@code index}. */
    void setUnsigned(int index, int value);
}
