# SPDX-License-Identifier: GPL-3.0-or-later
# unicodedata.normalize and is_normalized, current and 3.2.0: the four forms of strings that exercise canonical
# ordering, blocked and unblocked composition, composition exclusions, singletons, Hangul (L+V, L+V+T, LV+T, a T
# outside the range), compatibility forms and the 3.2.0 corrections; crcs of the four forms of every BMP code point
# below 0x3400 and of the Hangul block; the result type for a str subclass (3.13 hands back a normalized subclass
# argument itself); the errors. Checked against the lane's CPython.
import unicodedata as U
import zlib

O = U.ucd_3_2_0
FORMS = ("NFC", "NFD", "NFKC", "NFKD")


def err(f, *a, **k):
    try:
        r = f(*a, **k)
        return "ok %s %s" % (ascii(r), type(r).__name__)
    except Exception as e:
        return "%s %s" % (type(e).__name__, ascii(str(e)))


TEXTS = [
    "", "abc", "é", "é", "ą́", "ą́", "ḍ̇", "q̣̇",
    "Ǻ", "Å", "Ω", "क़", "ཱི", "̈́", "가", "각",
    "각", "가ᆧ", "가ᇃ", "ᄀ가", "ﬁ", "①½", "ẛ̣",
    "à֮̀̕b", "آ", "ো", "ୋ", "ဦ",
    "\U0001d15e", "\U0001d160", "\U00011099\U000110ba", "\U00011131\U00011127", "゙゚", "が",
    "陋", "\U0002f868", "\U0002f874", "\U0002f91f", "\U0002f95f", "\U0002f9bf", "⾆",
    "x" + "̖́" * 15 + "̀", "̀" * 25 + "̖" * 3, "\ud800́", "Ą̊́",
    "เก", "΅", "΅", "΅", "ϓϔ",
]
for t in TEXTS:
    print(ascii(t), " ".join(ascii(U.normalize(f, t)) for f in FORMS), "|",
          " ".join(ascii(O.normalize(f, t)) for f in FORMS))
    print("  ", "".join("YN"[not U.is_normalized(f, t)] for f in FORMS), "".join("YN"[not O.is_normalized(f, t)] for f in FORMS))

for db, tag in ((U, "cur"), (O, "old")):
    for f in FORMS:
        crc = 0
        for cp in list(range(0x3400)) + list(range(0xAC00, 0xD7A4, 7)) + list(range(0xF900, 0xFB50)):
            crc = zlib.crc32(db.normalize(f, chr(cp)).encode("utf-8", "surrogatepass"), crc)
        print(tag, f, "%08x" % crc)


class S(str):
    pass


for db in (U, O):
    print(err(db.normalize, "NFC", S("abc")), err(db.normalize, "NFD", S("é")), err(db.normalize, S("NFC"), S("a")))
    print(err(db.normalize, "NFC", S("")), err(db.normalize, "XX", ""), err(db.is_normalized, "XX", ""))
    print(err(db.normalize, "nfc", "a"), err(db.normalize, "NFC", 5), err(db.normalize, 5, "a"), err(db.normalize, None, "a"))
    print(err(db.normalize), err(db.normalize, "NFC"), err(db.normalize, "NFC", "a", "b"), err(db.normalize, "NFC", unistr="a"))
    print(err(db.is_normalized, "NFC", 5), err(db.is_normalized, 5, "a"), err(db.is_normalized, "NFC"), err(db.is_normalized, "X", "a"))
s = "abc"
print(U.normalize("NFC", s) is s, U.normalize("NFKD", "éa") == "éa")
