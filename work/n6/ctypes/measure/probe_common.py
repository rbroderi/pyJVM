# SPDX-License-Identifier: GPL-3.0-or-later
# Shared helpers of the N6 ctypes probes (work/n6/ctypes/measure/probe_A.py ... probe_H.py).
# A probe prints one row per line: "<label>\t<result>". Addresses are scrubbed, so the output is comparable between
# CPython and pyJVM on the same lane and OS. Run: <python> probe_X.py > probe_X.<os>-<lane>.out
import os
import re
import sys

_ADDR = re.compile(r"0x[0-9a-fA-F]{5,}")


def _fmt(value):
    text = repr(value) if not isinstance(value, str) else value
    text = _ADDR.sub("0xADDR", text)
    text = text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return "".join(ch if " " <= ch < "\x7f" else ("\\x%02x" % ord(ch) if ord(ch) < 256 else "\\u%04x" % ord(ch)) for ch in text)


def show(label, fn=None):
    """Print label and the result (or 'ExcType: message') of fn(). With fn=None the label is a section line."""
    if fn is None:
        print("== " + label)
        return
    try:
        result = fn()
    except BaseException as exc:  # noqa: BLE001 - the probe records every outcome
        result = "%s: %s" % (type(exc).__name__, exc)
        print("%s\t!%s" % (label, _fmt(result)), flush=True)
        return
    print("%s\t%s" % (label, _fmt(result)), flush=True)


def libc():
    import ctypes
    if os.name == "nt":
        return ctypes.CDLL("ucrtbase")
    return ctypes.CDLL(None)


def lane():
    return "%d.%d" % sys.version_info[:2]


def header(name):
    print("# %s os=%s lane=%s" % (name, os.name, lane()))
