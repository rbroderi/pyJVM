# SPDX-License-Identifier: GPL-3.0-or-later
# unicodedata character properties, current and 3.2.0 (ucd_3_2_0): category, bidirectional, combining, mirrored,
# east_asian_width, decomposition (Hangul is algorithmic), decimal/digit/numeric with and without a default; a crc of
# every property over the BMP's first 0x3400 code points and a stride through the rest; the module attributes, the UCD
# type (no instances, no subclass, readonly unidata_version) and the argument errors (3.13 words a wrong-length str
# differently and keeps a str subclass). Checked against the lane's CPython.
import unicodedata as U
import zlib

O = U.ucd_3_2_0
print("version", U.unidata_version, O.unidata_version, type(O).__name__)


def err(f, *a, **k):
    try:
        r = f(*a, **k)
        return "ok %s %s" % (ascii(r), type(r).__name__)
    except Exception as e:
        return "%s %s" % (type(e).__name__, ascii(str(e)))


def row(db, c):
    return "|".join(str(x) for x in (db.category(c), db.bidirectional(c), db.combining(c), db.mirrored(c),
                                     db.east_asian_width(c), db.decomposition(c), db.decimal(c, None),
                                     db.digit(c, None), db.numeric(c, None)))


SAMPLES = ["a", "A", "0", "½", "⅕", "٠", "²", "①", "一", "兆", "́", "ͅ",
           "é", "ẛ", "가", "각", "힣", "ᄀ", "ᆨ", "ﬁ", "Ω", "Å", "ཱི",
           " ", "　", "Ａ", "\ud800", "", "￾", "\U0001d7ce", "\U0001f600", "\U00020000",
           "\U0002fa1d", "\U000e0001", "\U0010ffff", "͸", "⃀", "฿", "ᴬ", "­", "‍",
           "(", ")", "༺", " ", "ჿ", "\U00011066", "\U0001e950", "\U000f0000"]
for c in SAMPLES:
    print("%04X" % ord(c), row(U, c), "/", row(O, c))

for db, tag in ((U, "cur"), (O, "old")):
    crc = {}
    for cp in list(range(0x3400)) + list(range(0x3400, 0x110000, 97)):
        c = chr(cp)
        k = cp >> 13
        crc[k] = zlib.crc32(row(db, c).encode(), crc.get(k, 0))
    print(tag, " ".join("%x:%08x" % kv for kv in sorted(crc.items())))

print("defaults", U.decimal("a", -1), U.digit("a", "d"), U.numeric("a", 1.5), O.numeric("⅕", None))
print("numbers", U.decimal("٣"), U.digit("²"), U.numeric("½"), U.numeric("兆"), U.numeric("万"))
for f in ("decimal", "digit", "numeric"):
    print(f, err(getattr(U, f), "a"), err(getattr(O, f), "a"))

# argument errors (module and UCD methods)
class S(str):
    pass


class X:
    pass


for db in (U, O):
    print(err(db.category, X()), err(db.category, None), err(db.category, 5), err(db.category, S("a")))
    print(err(db.category, "ab"), err(db.category, ""), err(db.category, S("ab")))
    print(err(db.category), err(db.category, "a", "b"), err(db.category, chr="a"))
    print(err(db.name), err(db.name, "a", 1, 2), err(db.name, chr="a"), err(db.name, 5), err(db.name, "ab"))
    print(err(db.decimal), err(db.decimal, "a", 1, 2), err(db.combining, 1.5), err(db.mirrored, "("))
print(err(U.UCD.category, "a"), err(type(O)), err(lambda: type("Z", (type(O),), {})))
print(err(setattr, O, "unidata_version", "x"), err(getattr, O, "foo"), err(setattr, O, "foo", 1))
print(err(delattr, O, "unidata_version"), err(delattr, O, "foo"))
# _ucnhash_CAPI (CPython's C API capsule) is absent in pyJVM: names with a leading underscore are left out
print(sorted(n for n in dir(U) if not n.startswith("_")))
print(sorted(n for n in dir(O) if not n.startswith("_")))
print(isinstance(O, U.UCD), U.UCD.__module__, U.UCD.__name__, U.__doc__.splitlines()[3])
