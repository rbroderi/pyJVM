# SPDX-License-Identifier: GPL-3.0-or-later
# 3.15's unicodedata additions: block, grapheme_cluster_break, indic_conjunct_break, extended_pictographic, isxidstart,
# isxidcontinue (module only, not on ucd_3_2_0), iter_graphemes with start/end (negative, beyond the end, reversed)
# over CR LF, Hangul jamo, regional indicator pairs, emoji ZWJ sequences, Indic conjuncts, prepend and spacing marks;
# the Segment and GraphemeBreakIterator types (no instances, no subclass, readonly start/end) and the errors. A lane
# without the functions (3.13, 3.14) prints one line saying so. Checked against the lane's CPython.
import unicodedata as U

if not hasattr(U, "iter_graphemes"):
    print("no 3.15 functions:", U.unidata_version, hasattr(U, "block"), hasattr(U.ucd_3_2_0, "block"))
    raise SystemExit(0)


def err(f, *a, **k):
    try:
        r = f(*a, **k)
        return "ok %s %s" % (ascii(r), type(r).__name__)
    except Exception as e:
        return "%s %s" % (type(e).__name__, ascii(str(e)))


for c in ["a", "\r", "\n", "\x00", "́", "‍", "्", "क", "ः", "؀", "ᄀ", "ᅡ",
          "ᆨ", "가", "각", "\U0001f1e6", "\U0001f600", "©", "\U000e0080", "\U0010ffff", "_", "1",
          "·", "℘", "︳"]:
    print("%04X" % ord(c), U.block(c), U.grapheme_cluster_break(c), U.indic_conjunct_break(c),
          U.extended_pictographic(c), U.isxidstart(c), U.isxidcontinue(c))

nblocks = len({U.block(chr(cp)) for cp in range(0, 0x110000, 64)})
print("blocks seen", nblocks)

TEXTS = ["", "a", "abc", "\r\n", "\n\r", "a\r\nb", "각", "ᄀ각", "\U0001f1e6\U0001f1e8\U0001f1e6",
         "\U0001f1e6\U0001f1e8\U0001f1e6\U0001f1e8x", "\U0001f469‍\U0001f469‍\U0001f467", "\U0001f600́‍\U0001f600",
         "a‍\U0001f600", "क्ष", "क्‍ष", "क््षि",
         "؀a", "aः", "\x00́", "é̂f", "\U0001f3f4\U000e0067\U000e0062\U000e007f", "ab́c"]
for t in TEXTS:
    print(ascii(t), [str(s) for s in U.iter_graphemes(t)], [repr(s) for s in U.iter_graphemes(t)])
for a in [(1,), (1, 3), (-2,), (0, -1), (5,), (3, 1), (-100, 100), (2, 2)]:
    print(a, [repr(s) for s in U.iter_graphemes("ab́cd\r\n", *a)])

it = U.iter_graphemes("abc")
s = next(it)
print(it.__iter__() is it, s.start, s.end, str(s), repr(s), type(s).__name__, type(it).__name__, type(s).__module__)
print(err(next, it), err(next, it), err(next, it), err(next, it), [str(x) for x in U.iter_graphemes("xy")])
print(err(lambda: s.foo), err(setattr, s, "end", 1), err(setattr, s, "start", 0))
print(err(delattr, s, "start"), err(delattr, s, "end"))
print(err(type(s)), err(type(it)), err(lambda: type("Z", (type(s),), {})), err(lambda: type("Z", (type(it),), {})))
print(err(U.iter_graphemes), err(U.iter_graphemes, "a", 1, 2, 3), err(U.iter_graphemes, "a", start=1), err(U.iter_graphemes, 5))
print(err(U.iter_graphemes, "a", 1.5), err(U.iter_graphemes, "a", None), err(U.iter_graphemes, "a", "1"),
      err(U.iter_graphemes, "a", 2 ** 70), err(U.iter_graphemes, "a", 0, -2 ** 70))
print(err(U.block, "ab"), err(U.block, 5), err(U.block), err(U.isxidstart, None), err(U.grapheme_cluster_break, x="a"))
print(hasattr(U.ucd_3_2_0, "block"), hasattr(U.ucd_3_2_0, "iter_graphemes"))
