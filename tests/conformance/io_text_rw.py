# Text files opened for reading and writing: what a write does to the decoded read-ahead of a seekable stream
# (CPython drops it, because a snapshot exists), for "r+", "w+", "a+" and iteration. Runs on POSIX and Windows.
import os
import shutil
import tempfile

D = tempfile.mkdtemp(prefix="pyjvm_io_text_rw_")
P = os.path.join(D, "f.txt")
DATA = "one\ntwo\nthree\nfour\n"


def fresh():
    with open(P, "w", newline="\n") as fh:
        fh.write(DATA)


def show(label, fn):
    try:
        r = fn()
    except BaseException as e:
        print(label, type(e).__name__, str(e).replace(D, "<D>"))
    else:
        print(label, repr(r))


try:
    # r+ : readline, tell, write, readline, seek, read
    fresh()
    with open(P, "r+", newline="\n") as fh:
        show("r+ readline", fh.readline)
        show("r+ tell", fh.tell)
        show("r+ write", lambda: fh.write("XY\n"))
        show("r+ tell after write", fh.tell)
        show("r+ readline after write", fh.readline)
        show("r+ seek 0", lambda: fh.seek(0))
        show("r+ read", fh.read)
    # w+ : a real w+ (truncates), write, seek(0), readline, tell, write, tell, readline, write at the end
    with open(P, "w+", newline="\n") as fh:
        show("w+ write", lambda: fh.write(DATA))
        show("w+ seek 0", lambda: fh.seek(0))
        show("w+ readline", fh.readline)
        show("w+ tell", fh.tell)
        show("w+ write Q", lambda: fh.write("Q"))
        show("w+ tell after write", fh.tell)
        show("w+ readline after write", fh.readline)
        show("w+ write R", lambda: fh.write("R"))
        show("w+ seek 0", lambda: fh.seek(0))
        show("w+ read", fh.read)
    # a+ : appends whatever the position
    fresh()
    with open(P, "a+", newline="\n") as fh:
        show("a+ readline", fh.readline)
        show("a+ write", lambda: fh.write("XY\n"))
        show("a+ readline after write", fh.readline)
        show("a+ seek 0", lambda: fh.seek(0))
        show("a+ read", fh.read)
    # iteration with a write between lines (iteration disables tell, so no snapshot is kept)
    fresh()
    with open(P, "r+", newline="\n") as fh:
        got = []
        for line in fh:
            got.append(line)
            fh.write("Z\n")
            if len(got) == 2:
                break
        print("r+ iteration", got)
    with open(P, newline="\n") as fh:
        show("file", fh.read)
    # non-ASCII text, a write after the first line
    with open(P, "wb") as fb:
        fb.write("café\nxyz\n".encode("utf-8"))
    with open(P, "r+", encoding="utf-8", newline="\n") as fh:
        show("utf8 readline", fh.readline)
        show("utf8 write", lambda: fh.write("!"))
        show("utf8 readline after", fh.readline)
finally:
    shutil.rmtree(D, ignore_errors=True)
