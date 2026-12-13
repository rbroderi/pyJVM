# SPDX-License-Identifier: GPL-3.0-or-later
# unicodedata.name and lookup, current and 3.2.0: stored names, Hangul syllables (built from jamo names, looked up
# case-insensitively with the longest jamo match), derived names (CJK, Tangut, ...: hex in either case, no leading 0,
# only inside their ranges), aliases and named sequences (current view only), a character newer than 3.2.0 (no name in
# the 3.2.0 view, but lookup finds it), a crc of the names of the first 0x3400 code points and a stride; the errors
# (name too long, NUL, bytes, bytearray, a lone surrogate). Checked against the lane's CPython.
import unicodedata as U
import zlib

O = U.ucd_3_2_0


def err(f, *a, **k):
    try:
        r = f(*a, **k)
        return "ok %s %s" % (ascii(r), type(r).__name__)
    except Exception as e:
        return "%s %s" % (type(e).__name__, ascii(str(e)))


for c in ["a", " ", "\x00", "\x7f", "é", "가", "각", "힣", "이", "一", "鿿", "㐀",
          "豈", "﩮", "\U00017000", "\U00018800", "\U00018b00", "\U0001b170", "\U00020000", "\U0002a6df",
          "\U0002f800", "\ud800", "", "\U0001f600", "⃀", "͸", "\U000e0100", "﻿", "ὠ"]:
    print("%04X" % ord(c), err(U.name, c), err(O.name, c), err(U.name, c, "-"))

for db, tag in ((U, "cur"), (O, "old")):
    crc = 0
    for cp in list(range(0x3400)) + list(range(0x3400, 0x110000, 89)):
        crc = zlib.crc32(db.name(chr(cp), "").encode(), crc)
    print(tag, "%08x" % crc)

NAMES = ["LATIN SMALL LETTER A", "latin small letter a", "Latin Small Letter A", "SPACE", "HANGUL SYLLABLE GA",
         "hangul syllable gagg", "HANGUL SYLLABLE I", "HANGUL SYLLABLE A", "HANGUL SYLLABLE ", "HANGUL SYLLABLE GAX",
         "HANGUL SYLLABLE KKWEOLH", "CJK UNIFIED IDEOGRAPH-4E00", "cjk unified ideograph-4e00", "CJK UNIFIED IDEOGRAPH-04E00",
         "CJK UNIFIED IDEOGRAPH-F900", "CJK UNIFIED IDEOGRAPH-4E0", "CJK UNIFIED IDEOGRAPH-4E00 ",
         "CJK COMPATIBILITY IDEOGRAPH-F900", "CJK UNIFIED IDEOGRAPH-110000", "TANGUT IDEOGRAPH-17000", "tangut ideograph-187f7", "TANGUT IDEOGRAPH-187F8", "TANGUT IDEOGRAPH-18D08",
         "TANGUT IDEOGRAPH-18D1E", "EGYPTIAN HIEROGLYPH-13460", "TANGUT COMPONENT-001",
         "NULL", "NUL", "VS1", "vs256", "BYTE ORDER MARK", "LATIN CAPITAL LETTER GHA", "KEYCAP NUMBER SIGN",
         "TAMIL CONSONANT K", "keycap digit zero", "GRINNING FACE", "NOT A NAME", " SPACE", "SPACE ", "a\x00b",
         "LATIN SMALL LETTER A\x00", "LATIN SMALL LETTER é"]
for n in NAMES:
    print(ascii(n), err(U.lookup, n), err(O.lookup, n))
print(err(U.lookup, "A" * 256), err(U.lookup, "A" * 257), err(U.lookup, b"SPACE"), err(U.lookup, bytearray(b"SPACE")))
print(err(U.lookup, memoryview(b"SPACE")), err(U.lookup, 5), err(U.lookup, None), err(U.lookup, "\ud800"))
print(err(U.lookup), err(U.lookup, "a", "b"), err(U.lookup, name="a"), err(O.lookup), err(O.lookup, name="a"))
print(err(U.lookup, b"\xff\xfe"), err(U.name, "ab"), err(U.name, 5), err(U.name), err(U.name, "a", 1, 2))
