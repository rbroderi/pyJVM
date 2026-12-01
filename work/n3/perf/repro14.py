# N3 ticket 14: one-line repros of the core defects found by the server tests. Run under CPython and pyJVM and compare.
# CPython 3.15 expected results are in the comments after each line. Uses a temporary directory only.
import array, os, shutil, tempfile

def t(name, fn):
    try:
        print(name, "->", ascii(fn()))
    except BaseException as e:
        print(name, "-> raises", type(e).__name__, ascii(str(e)))

class HE(Exception):
    pass

class LTL(HE):
    def __init__(self, what):
        HE.__init__(self, "got more than %d bytes when reading %s" % (65536, what))

t("subclass init via base", lambda: LTL("status line").args)  # ('got more than 65536 bytes when reading status line',)
t("Exception.__init__ via HE", lambda: HE.__init__)  # <slot wrapper '__init__' of 'BaseException' objects>

def addbytes():
    b = b""
    b += array.array("b", b"ab")
    return b
t("bytes += array", addbytes)  # b'ab'
t("bytes + memoryview", lambda: b"x" + memoryview(b"ab"))  # b'xab'

class Q(dict):
    def __missing__(self, k):
        v = k * 2
        self[k] = v
        return v
q = Q()
t("dict.__missing__ direct", lambda: q[3])  # 6
t("dict.__missing__ bound __getitem__", lambda: Q().__getitem__(4))  # 8
t("map over bound __getitem__", lambda: list(map(Q().__getitem__, b"ab")))  # [194, 196]

# os paths with lone surrogates (surrogateescape): test_httpservers test_list_dir_{undecodable,unencodable}_*
d = tempfile.mkdtemp()
try:
    for label, name in (("undecodable", "a\udce7w\udcf0.dir"), ("unencodable", "a-\udcff.dir")):
        p = os.path.join(d, name)
        t("mkdir " + label, lambda: os.mkdir(p))  # None
        t("listdir " + label, lambda: sorted(os.listdir(d)))  # contains the name with surrogates
        t("isdir " + label, lambda: os.path.isdir(p))  # True
        fp = os.path.join(d, "f" + name)
        def mk():
            with open(fp, "wb") as f:
                f.write(b"x")
            return os.path.getsize(fp)
        t("open/getsize " + label, mk)  # 1
        t("fsencode " + label, lambda: os.fsencode(name))  # b'a\xe7w\xf0.dir' / b'a-\xff.dir'
        t("scandir " + label, lambda: sorted(e.name for e in os.scandir(d)))
finally:
    shutil.rmtree(d.encode(), ignore_errors=True)
