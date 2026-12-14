# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-8: mmap's argument errors: the constructor's keywords and conversions, and each method's arity and types.
import mmap
import sys


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        if isinstance(e, OSError):
            print(label, type(e).__name__, e.errno)
        else:
            print(label, type(e).__name__, e)
    else:
        print(label, "ok", repr(r))


# ---- the constructor ----
show("no args", lambda: mmap.mmap())
show("one arg", lambda: mmap.mmap(-1))
show("length kw", lambda: len(mmap.mmap(-1, length=8)))
show("both kw", lambda: len(mmap.mmap(fileno=-1, length=8)))
show("unknown kw", lambda: mmap.mmap(-1, 8, acess=1))
show("unknown kw 2", lambda: mmap.mmap(-1, 8, bogus=1))
show("twice", lambda: mmap.mmap(-1, 8, fileno=-1))
show("too many", lambda: mmap.mmap(-1, 8, 0, 0, 0, 0, 0, 0))
show("many kw", lambda: mmap.mmap(fileno=-1, length=8, access=0, offset=0, a=1, b=2, c=3, d=4))
show("str length", lambda: mmap.mmap(-1, "8"))
show("float length", lambda: mmap.mmap(-1, 8.0))
show("huge length", lambda: mmap.mmap(-1, 2 ** 64))
show("negative length", lambda: mmap.mmap(-1, -8))
show("str fileno", lambda: mmap.mmap("x", 8))
show("huge fileno", lambda: mmap.mmap(2 ** 40, 8))
show("huge offset", lambda: mmap.mmap(-1, 8, offset=2 ** 64))
show("negative offset", lambda: mmap.mmap(-1, 8, offset=-4096))
show("access str", lambda: mmap.mmap(-1, 8, access="r"))
show("access huge", lambda: mmap.mmap(-1, 8, access=2 ** 40))
show("access bad", lambda: mmap.mmap(-1, 8, access=4))
show("access -1", lambda: mmap.mmap(-1, 8, access=-1))
show("kw None access", lambda: mmap.mmap(-1, 8, access=None))
show("keywords not str", lambda: mmap.mmap(-1, 8, **{1: 2}))
show("new on int", lambda: mmap.mmap.__new__(int, -1, 8))
show("new on object", lambda: mmap.mmap.__new__(object, -1, 8))
show("pickle", lambda: __import__("pickle").dumps(mmap.mmap(-1, 4)))
show("copy", lambda: __import__("copy").copy(mmap.mmap(-1, 4)))
show("closed set", lambda: setattr(mmap.mmap(-1, 4), "closed", True))
show("type attr set", lambda: setattr(mmap.mmap, "foo", 1))
if sys.platform == "win32":
    show("tagname int", lambda: mmap.mmap(-1, 8, 5))
    show("tagname nul", lambda: mmap.mmap(-1, 8, "a\0b"))
    show("tagname kw", lambda: len(mmap.mmap(-1, 8, tagname=None)))
    show("trackfd", lambda: len(mmap.mmap(-1, 8, trackfd=False)))
    show("six positional", lambda: mmap.mmap(-1, 8, None, 0, 0, True))
else:
    show("flags kw", lambda: len(mmap.mmap(-1, 8, flags=mmap.MAP_PRIVATE)))
    show("prot kw", lambda: len(mmap.mmap(-1, 8, prot=mmap.PROT_READ)))
    show("access and flags", lambda: mmap.mmap(-1, 8, flags=mmap.MAP_PRIVATE, access=mmap.ACCESS_READ))
    show("access and prot", lambda: mmap.mmap(-1, 8, prot=mmap.PROT_READ, access=mmap.ACCESS_WRITE))
    show("flags str", lambda: mmap.mmap(-1, 8, "x"))
    show("flags huge", lambda: mmap.mmap(-1, 8, 2 ** 40))
    show("flags beyond long", lambda: mmap.mmap(-1, 8, 2 ** 70))
    show("seven positional", lambda: mmap.mmap(-1, 8, 1, 3, 0, 0, True))
    show("six positional none", lambda: mmap.mmap(-1, 8, 1, 3, 0, None))
    show("trackfd kw", lambda: len(mmap.mmap(-1, 8, trackfd=False)))
    show("zero length", lambda: mmap.mmap(-1, 0))

m = mmap.mmap(-1, 16)
# ---- the methods' arity and conversions ----
calls = [
    ("close 1", lambda: m.close(1)), ("close kw", lambda: m.close(x=1)),
    ("read_byte 1", lambda: m.read_byte(1)), ("readline 1", lambda: m.readline(1)), ("tell 1", lambda: m.tell(1)),
    ("size 1", lambda: m.size(1)), ("seekable 1", lambda: m.seekable(1)), ("enter 1", lambda: m.__enter__(1)),
    ("read 2", lambda: m.read(1, 2)), ("read str", lambda: m.read("1")), ("read float", lambda: m.read(1.0)),
    ("read huge", lambda: m.read(2 ** 64)), ("read kw", lambda: m.read(n=1)),
    ("write 0", lambda: m.write()), ("write 2", lambda: m.write(b"a", b"b")), ("write str", lambda: m.write("a")),
    ("write int", lambda: m.write(1)), ("write kw", lambda: m.write(data=b"a")),
    ("write_byte 0", lambda: m.write_byte()), ("write_byte str", lambda: m.write_byte(b"a")),
    ("write_byte 256", lambda: m.write_byte(256)), ("write_byte -1", lambda: m.write_byte(-1)),
    ("write_byte huge", lambda: m.write_byte(2 ** 40)), ("write_byte beyond long", lambda: m.write_byte(2 ** 70)),
    ("seek 0", lambda: m.seek()), ("seek 3", lambda: m.seek(0, 0, 0)), ("seek str", lambda: m.seek("0")),
    ("seek whence str", lambda: m.seek(0, "0")), ("seek whence huge", lambda: m.seek(0, 2 ** 40)),
    ("seek huge", lambda: m.seek(2 ** 64)), ("seek kw", lambda: m.seek(pos=0)),
    ("move 2", lambda: m.move(0, 1)), ("move str", lambda: m.move("0", 1, 1)), ("move kw", lambda: m.move(0, 0, count=1)),
    ("find 0", lambda: m.find()), ("rfind str start", lambda: m.rfind(b"a", "0")), ("find None end", lambda: m.find(b"a", 0, None)),
    ("find float", lambda: m.find(b"a", 1.0)),
    ("flush 3", lambda: m.flush(0, 1, 2)), ("flush str", lambda: m.flush("0")), ("flush kw", lambda: m.flush(offset=0)),
    ("flush None size", lambda: m.flush(0, None)),
    ("resize 0", lambda: m.resize()), ("resize str", lambda: m.resize("1")), ("resize kw", lambda: m.resize(newsize=1)),
    ("resize huge", lambda: mmap.mmap(-1, 4).resize(2 ** 63 - 1)),
    ("exit 0", lambda: mmap.mmap(-1, 4).__exit__()), ("exit kw", lambda: mmap.mmap(-1, 4).__exit__(a=1)),
    ("exit 4", lambda: mmap.mmap(-1, 4).__exit__(1, 2, 3, 4)),
    ("buffer 0", lambda: m.__buffer__()), ("buffer str", lambda: m.__buffer__("0")),
    ("buffer huge", lambda: m.__buffer__(2 ** 40)), ("buffer kw", lambda: m.__buffer__(flags=0)),
    ("release int", lambda: m.__release_buffer__(1)), ("release other", lambda: m.__release_buffer__(memoryview(b"ab"))),
    ("getitem tuple", lambda: m[0, 1]), ("setitem tuple", lambda: m.__setitem__((0, 1), 1)),
    ("setitem float value", lambda: m.__setitem__(0, 1.0)), ("setitem huge value", lambda: m.__setitem__(0, 2 ** 70)),
    ("setitem huge index", lambda: m.__setitem__(2 ** 70, 1)),
]
if sys.version_info >= (3, 15):
    calls += [("flush flags", lambda: m.flush(0, 16, flags=0)), ("flush flags huge", lambda: m.flush(flags=2 ** 40)),
              ("flush 4", lambda: m.flush(0, 1, 2, 3)), ("set_name 0", lambda: m.set_name()),
              ("set_name int", lambda: m.set_name(1)), ("set_name nul", lambda: m.set_name("a\0")),
              ("set_name surrogate", lambda: m.set_name("\udc80")), ("set_name long", lambda: m.set_name("x" * 70)),
              ("set_name", lambda: m.set_name("abc"))]
for label, call in calls:
    show(label, call)
mv = m.__buffer__(0)
print(type(mv).__name__, mv.readonly, len(mv))
show("release ok", lambda: m.__release_buffer__(mv))
show("release again", lambda: m.__release_buffer__(mv))
m.close()
show("close after", lambda: m.close())

# ---- a conversion that closes the map runs before the check ----
class Closer:
    def __init__(self, target):
        self.target = target

    def __index__(self):
        self.target.close()
        return 0


# (3.13 checks the map before converting, then seeks or resizes the closed map: seek returns 0, resize fails in mremap;
# pyJVM checks again after the conversion, so these three are compared from 3.14 on)
for name in ("seek", "read", "resize") if sys.version_info >= (3, 14) else ():
    c = mmap.mmap(-1, 8)
    show("closed by index " + name, lambda: getattr(c, name)(Closer(c)))
c = mmap.mmap(-1, 8)
show("closed by index getitem", lambda: c[Closer(c)])
c = mmap.mmap(-1, 8)
show("closed by index setitem", lambda: c.__setitem__(0, Closer(c)))
c = mmap.mmap(-1, 8)
show("closed by index find", lambda: c.find(b"a", Closer(c)))
c = mmap.mmap(-1, 8)
show("closed by index slice", lambda: c[Closer(c):])
