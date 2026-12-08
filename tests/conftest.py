# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared test settings.

Every runtime build made by the tests (``build_runtime``, in this process or in a subprocess that inherits the environment)
keeps its compiled standard library entries in the repository's git-ignored ``.pyjvm-cache/stdlib`` (N6 ctypes ticket
10c), which persists across runs; the user's ``~/.cache/pyjvm-native`` is never written for them."""
from __future__ import annotations

import os
from pathlib import Path

os.environ["PYJVM_STDLIB_CACHE"] = str(Path(__file__).resolve().parent.parent / ".pyjvm-cache" / "stdlib")
