# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
"""Language lanes of the _ctypes package (plan 1.6): every lane branch in the package uses these names and nothing else."""
import sys as _sys

V313 = _sys.version_info < (3, 14)
GE314 = _sys.version_info >= (3, 14)
GE315 = _sys.version_info >= (3, 15)
