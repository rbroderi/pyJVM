# SPDX-License-Identifier: GPL-3.0-or-later
# A decode error handler that changes exc.object: CPython re-reads the object after every handler call (it must be
# bytes), decoding goes on over the new buffer and the returned position is checked against its length. Covers utf-8,
# ascii, latin-1, utf-16 (-le, -be) and utf-32 (-le, -be), test_codeccallbacks' test_crashing_decode_handler inputs, a
# non-bytes object, out-of-range and negative positions. Every handler gives up after a few calls, so it never spins.
import codecs

CAP = 6


class GaveUp(Exception):
    pass


def handler(new_object, position, replacement="�"):
    calls = []

    def h(exc):
        if not isinstance(exc, UnicodeDecodeError):
            raise TypeError("don't know how to handle %r" % exc)
        calls.append((exc.start, exc.end, len(exc.object)))
        if len(calls) > CAP:
            raise GaveUp("more than %d calls" % CAP)
        if new_object is not None:
            exc.object = new_object(exc) if callable(new_object) else new_object
        return (replacement, position(exc))
    return h, calls


def run(label, data, enc, new_object, position):
    h, calls = handler(new_object, position)
    name = "t.handler_object." + label
    codecs.register_error(name, h)
    try:
        out = ascii(data.decode(enc, name))
    except Exception as e:
        out = "%s: %s" % (type(e).__name__, e)
    print(label, enc, out, calls)


ENCODINGS = ["utf-8", "ascii", "latin-1", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"]
BAD = {"utf-8": b"a\xffb", "ascii": b"a\xffb", "latin-1": b"a\xffb", "utf-16": b"\x00", "utf-16-le": b"a\x00\x00\xdc",
       "utf-16-be": b"\x00a\xdc\x00", "utf-32": b"\x00", "utf-32-le": b"a\x00\x00\x00\x00\x00\x11\x00",
       "utf-32-be": b"\x00\x00\x00a\x00\x11\x00\x00"}

for enc in ENCODINGS:
    data = BAD[enc]
    run("longer", data, enc, b"\x00" * 8, lambda e: e.start)
    run("shorter", data, enc, b"", lambda e: 0)
    run("same", data, enc, None, lambda e: e.end)
    run("str", data, enc, "abc", lambda e: e.start)
    run("bytearray", data, enc, bytearray(b"ab"), lambda e: e.start)
    run("oob", data, enc, b"\x00\x00", lambda e: 3)
    run("neg", data, enc, b"\x00\x00\x00\x00", lambda e: -2)
    run("negoob", data, enc, b"\x00\x00", lambda e: -5)
    run("ascii-tail", data, enc, lambda e: e.object[:e.end] + b"zz" * 2, lambda e: e.end)

# the escape codecs and charmap use the same rule
for enc, data in [("unicode-escape", b"a\\u123gb"), ("raw-unicode-escape", b"a\\u123gb"), ("unicode-escape", b"a\\"),
                  ("unicode-escape", b"\\N{nope}x"), ("unicode-escape", b"\\N"), ("unicode-escape", b"\\U00110000")]:
    run("esc-shorter", data, enc, b"", lambda e: 0)
    run("esc-longer", data, enc, b"z\\x41" * 2, lambda e: 0)
    run("esc-str", data, enc, "abc", lambda e: e.start)
cm, cm_calls = handler(b"ab", lambda e: 0)
codecs.register_error("t.handler_object.charmap", cm)
try:
    print("charmap", ascii(codecs.charmap_decode(b"\x01\x00", "t.handler_object.charmap", {0: "x", 97: "A", 98: "B"})), cm_calls)
except Exception as e:
    print("charmap", type(e).__name__, e, cm_calls)

# test_codeccallbacks.test_mutating_decode_handler (utf-7 left out: its decoder is not this one)
for enc, data in [("ascii", b"\xff"), ("utf-8", b"\xff"), ("utf-16", b"\xff"), ("utf-32", b"\xff"),
                  ("unicode-escape", b"\\u123g"), ("raw-unicode-escape", b"\\u123g")]:
    run("mutating42", data, enc, 42, lambda e: 0)
    run("mutating", data, enc, b"", lambda e: 0)

# the consumed count: with final=True it is the original input length, whatever the handler did to exc.object
for label, new in (("empty", b""), ("longer", b"\x00" * 12)):
    h, h_calls = handler(new, lambda e: 0)
    codecs.register_error("t.handler_object.count_" + label, h)
    for fn, data in ((codecs.utf_8_decode, b"a\xffbc"), (codecs.utf_16_le_decode, b"a\x00\x00\xdcb\x00"),
                     (codecs.utf_32_le_decode, b"a\x00\x00\x00\x00\x00\x11\x00b\x00\x00\x00")):
        for final in (True, False):
            h_calls.clear()
            try:
                print("count", label, fn.__name__, final, ascii(fn(data, "t.handler_object.count_" + label, final)), h_calls)
            except Exception as e:
                print("count", label, fn.__name__, final, type(e).__name__, e)
    # incremental decoders after a mutating handler: the returned text and the buffered state
    for enc, chunks in (("utf-8", [b"a\xff", b"bc"]), ("utf-32", [b"\xff\xfe\x00\x00a\x00\x00\x00", b"\x00\x00\x11\x00b\x00\x00\x00"]),
                        ("utf-16", [b"\xff\xfea\x00", b"\x00\xdcb\x00"])):
        h_calls.clear()
        dec = codecs.getincrementaldecoder(enc)("t.handler_object.count_" + label)
        out = []
        try:
            for k, chunk in enumerate(chunks):
                out.append(ascii(dec.decode(chunk, final=k == len(chunks) - 1)))
                out.append(repr(dec.getstate()))
            out.append(ascii(dec.decode(b"", final=True)))
        except Exception as e:
            out.append("%s: %s" % (type(e).__name__, e))
        print("incremental", label, enc, " ".join(out), h_calls)

# test_codeccallbacks.test_crashing_decode_handler
fwd, fwd_calls = handler(None, lambda e: e.start + 1)
codecs.register_error("t.handler_object.forward", fwd)
for data, enc in [(b"\xd8\xd8\xd8\xd8\xd8\x00\x00\x00", "utf-16-le"), (b"\xd8\xd8\xd8\xd8\x00\xd8\x00\x00", "utf-16-be"),
                  (b"\x11\x11\x11\x11\x11\x00\x00\x00\x00\x00\x00", "utf-32-le"),
                  (b"\x11\x11\x11\x00\x00\x11\x11\x00\x00\x00\x00", "utf-32-be")]:
    fwd_calls.clear()
    try:
        print("forward", enc, ascii(data.decode(enc, "t.handler_object.forward")), len(fwd_calls))
    except Exception as e:
        print("forward", enc, type(e).__name__, e)
for enc in ("utf-16", "utf-32"):
    run("replace_with_long", b"\x00", enc, b"\x00" * 8, lambda e: e.start)

# encode side: the out-of-range text names the adjusted position
for pos in (-100, 100):
    codecs.register_error("t.handler_object.enc%d" % pos, lambda e, p=pos: ("?", p))
    for enc in ("utf-8", "ascii", "latin-1", "utf-16-le", "utf-32-be"):
        try:
            "a\udc80".encode(enc, "t.handler_object.enc%d" % pos)
        except Exception as e:
            print("encode", pos, enc, type(e).__name__, e)
