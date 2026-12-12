# SPDX-License-Identifier: GPL-3.0-or-later
"""``python -m pyjvm315.ext <command>``: the same as the ``pyjvm-ext`` command."""
from .cli import main

raise SystemExit(main())
