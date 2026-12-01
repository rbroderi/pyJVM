# SPDX-License-Identifier: GPL-3.0-or-later
"""C1 ticket 2: the path functions of ``posix`` on kernel descriptors (libc and getdents64), run under pyJVM."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="kernel descriptors are Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-paths-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run(kit, script: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    runtime, selfhosted = kit
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    out = tmp_path / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    env = os.environ.copy()
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=300)


# every script works inside one mkdtemp directory of its own and removes it in a finally
DESCRIPTORS = '''
import os, shutil, tempfile

def nfds():
    return len(os.listdir("/proc/self/fd"))

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t2_fd_")
try:
    os.listdir(tmp)                    # warm-up: class loading, first-use buffers
    for e in os.scandir(tmp):
        pass
    base = nfds()
    for i in range(2000):
        d = os.path.join(tmp, "d%d" % (i % 7))
        os.mkdir(d)
        os.listdir(tmp)
        with os.scandir(tmp) as it:
            list(it)
        os.rmdir(d)
    print("after rounds", nfds() - base)
    f = os.path.join(tmp, "file")
    with open(f, "w") as fh:
        fh.write("x")
    for i in range(200):
        for bad in (os.path.join(tmp, "missing"), f):
            try:
                os.listdir(bad)
            except OSError:
                pass
            try:
                os.scandir(bad)
            except OSError:
                pass
    print("after failures", nfds() - base)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_no_descriptor_leak(jvm_kit, tmp_path):
    proc = _run(jvm_kit, DESCRIPTORS, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "after rounds 0\nafter failures 0\nFalse\n"


BIG = '''
import os, shutil, tempfile, threading

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t2_big_")
try:
    big = os.path.join(tmp, "big")
    os.mkdir(big)
    names = set()
    for i in range(5000):
        n = "entry_%05d" % i
        with open(os.path.join(big, n), "w"):
            pass
        names.add(n)
    got = os.listdir(big)
    print(len(got), set(got) == names, len(list(os.scandir(big))))
    long_name = "n" * 255
    os.mkdir(os.path.join(tmp, long_name))
    print(os.listdir(tmp).count(long_name), [e.name == long_name and e.is_dir() for e in os.scandir(tmp) if len(e.name) == 255])
    try:
        os.mkdir(os.path.join(tmp, "n" * 256))
    except OSError as e:
        print(type(e).__name__, e.errno)

    # relative paths act in the working directory
    old = os.getcwd()
    os.chdir(tmp)
    try:
        os.mkdir("rel")
        print(os.path.isdir(os.path.join(tmp, "rel")), "rel" in os.listdir(), "rel" in os.listdir("."))
        print(sorted(e.path for e in os.scandir() if e.name == "rel"))
        os.rename("rel", "rel2")
        print(os.path.isdir(os.path.join(tmp, "rel2")), os.path.exists("rel"))
        os.rmdir("rel2")
        print(os.path.exists(os.path.join(tmp, "rel2")))
    finally:
        os.chdir(old)

    # 8 threads x 200 listdir
    errors = []
    def work():
        try:
            for i in range(200):
                if len(os.listdir(big)) != 5000:
                    errors.append("short")
        except BaseException as e:
            errors.append(repr(e))
    ts = [threading.Thread(target=work) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(120)
    print(errors)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_large_directories_relative_paths_threads(jvm_kit, tmp_path):
    proc = _run(jvm_kit, BIG, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == (
        "5000 True 5000\n"
        "1 [True]\n"
        "OSError 36\n"
        "True True True\n"
        "['./rel']\n"
        "True False\n"
        "False\n"
        "[]\n"
        "False\n"
    )


TREES = r'''
import os, shutil, tempfile

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t2_tree_")
try:
    root = os.path.join(tmp, "r\udce9")
    os.makedirs(os.path.join(root, "a\udcff", "b\udcfe"))
    for d in (root, os.path.join(root, "a\udcff"), os.path.join(root, "a\udcff", "b\udcfe")):
        with open(os.path.join(d, "f\udce1.txt"), "w") as fh:
            fh.write("x")
    walked = sorted((os.path.relpath(r, tmp), sorted(d), sorted(f)) for r, d, f in os.walk(root))
    print(ascii(walked))
    with tempfile.TemporaryDirectory(dir=tmp, prefix="s\udce2") as td:
        os.mkdir(os.path.join(td, "x\udcfd"))
        print(len(os.listdir(td)))
    print(len([n for n in os.listdir(tmp) if n.startswith("s")]))
    shutil.rmtree(root)
    print(os.path.exists(root), os.listdir(tmp))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_trees_with_surrogate_names(jvm_kit, tmp_path):
    proc = _run(jvm_kit, TREES, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == (
        r"[('r\udce9', ['a\udcff'], ['f\udce1.txt']), ('r\udce9/a\udcff', ['b\udcfe'], ['f\udce1.txt']), "
        r"('r\udce9/a\udcff/b\udcfe', [], ['f\udce1.txt'])]" "\n"
        "1\n0\nFalse []\nFalse\n"
    )


# C1 ticket 3: os.uname and os.mkfifo. Nothing host-specific is printed; the FIFO is opened non-blocking, read end first,
# and closed in a finally; every file is in the script's own mkdtemp directory.
UNAME_THREADS = '''
import os, platform, threading

FIELDS = ("sysname", "nodename", "release", "version", "machine")
first = os.uname()
errors = []

def work():
    try:
        for i in range(200):
            u = os.uname()
            if u != first or u.machine != "x86_64" or len(u) != 5:
                errors.append("different")
    except BaseException as e:
        errors.append(type(e).__name__)

ts = [threading.Thread(target=work) for _ in range(8)]
for t in ts:
    t.start()
for t in ts:
    t.join(120)
print(errors, any(t.is_alive() for t in ts))
p = platform.uname()
print([a == b for a, b in zip(tuple(p)[:5], tuple(first))])
print(platform.system(), platform.machine() == first.machine, platform.release() == first.release)
'''


def test_uname_threads_and_platform(jvm_kit, tmp_path):
    proc = _run(jvm_kit, UNAME_THREADS, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "[] False\n[True, True, True, True, True]\nLinux True True\n"


FIFO = '''
import os, shutil, stat, tempfile

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t3_fifo_")
try:
    p = os.path.join(tmp, "q")
    os.mkfifo(p, 0o600)
    print(stat.S_ISFIFO(os.stat(p).st_mode))
    r = w = None
    try:
        r = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        w = os.open(p, os.O_WRONLY | os.O_NONBLOCK)
        total = b""
        for i in range(50):
            os.write(w, b"hi%d;" % i)
            total += os.read(r, 100)
        print(total == b"".join(b"hi%d;" % i for i in range(50)))
    finally:
        for fd in (w, r):
            if fd is not None:
                os.close(fd)
    for i in range(300):
        q = os.path.join(tmp, "n%d" % i)
        os.mkfifo(q)
        os.unlink(q)
    print(len([n for n in os.listdir(tmp)]))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_mkfifo_round_trip(jvm_kit, tmp_path):
    proc = _run(jvm_kit, FIFO, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "True\nTrue\n1\nFalse\n"


# C1 ticket 20: chmod, access, link, symlink, readlink, utime on libc. Every file is in the script's own mkdtemp
# directory; nothing outside it changes mode; the tests do not run as root.
T20_DESCRIPTORS = '''
import os, shutil, tempfile

def nfds():
    return len(os.listdir("/proc/self/fd"))

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t20_fd_")
try:
    f = os.path.join(tmp, "f")
    with open(f, "w") as fh:
        fh.write("x")
    os.symlink("f", os.path.join(tmp, "w"))
    def round(i):
        l = os.path.join(tmp, "l%d" % (i % 5))
        s = os.path.join(tmp, "s%d" % (i % 5))
        os.chmod(f, 0o600 + (i % 2))
        os.access(f, os.R_OK)
        os.link(f, l)
        os.symlink("f", s)
        os.readlink(s)
        os.utime(f, ns=(i, i))
        os.utime(f)
        os.unlink(l)
        os.unlink(s)
    round(0)                           # warm-up: class loading, first-use buffers
    base = nfds()
    for i in range(2000):
        round(i)
    print("after rounds", nfds() - base)
    for i in range(200):
        for fn, args in ((os.chmod, (os.path.join(tmp, "no"), 0o600)), (os.readlink, (f,)), (os.link, (os.path.join(tmp, "no"), os.path.join(tmp, "x"))),
                         (os.utime, (os.path.join(tmp, "no"), (1, 2))), (os.symlink, ("f", f))):
            try:
                fn(*args)
            except OSError:
                pass
    print("after failures", nfds() - base)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_no_descriptor_leak_path_functions(jvm_kit, tmp_path):
    proc = _run(jvm_kit, T20_DESCRIPTORS, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "after rounds 0\nafter failures 0\nFalse\n"


T20_VALUES = '''
import os, shutil, stat, tempfile

tmp = tempfile.mkdtemp(prefix="pyjvm_c1t20_val_")
old = os.getcwd()
try:
    # a relative symlink target is stored as given and survives a change of directory
    sub = os.path.join(tmp, "sub")
    os.mkdir(sub)
    with open(os.path.join(tmp, "target.txt"), "w") as fh:
        fh.write("t")
    os.chdir(sub)
    try:
        os.symlink("../target.txt", "rel")
        print(os.readlink("rel"), os.path.exists("rel"))
        os.chdir(tmp)
        print(os.readlink("sub/rel"), os.path.exists("sub/rel"), os.readlink(os.path.join(sub, "rel")))
    finally:
        os.chdir(old)

    # a long target is never truncated
    for n in (1023, 1024, 1025, 3000, 4000):
        t = "x" * n
        os.symlink(t, os.path.join(tmp, "long%d" % n))
        r = os.readlink(os.path.join(tmp, "long%d" % n))
        print(n, len(r), r == t, len(os.readlink(os.fsencode(os.path.join(tmp, "long%d" % n)))))

    # utime keeps nanoseconds
    p = os.path.join(tmp, "target.txt")
    ns = (1700000000123456789, 1700000001987654321)
    os.utime(p, ns=ns)
    st = os.stat(p)
    print(st.st_atime_ns == ns[0], st.st_mtime_ns == ns[1])
    os.utime(p, (1.25, 2.5))
    st = os.stat(p)
    print(st.st_atime_ns, st.st_mtime_ns)

    # shutil, tempfile and pathlib on a temp tree
    src, dst = os.path.join(tmp, "src"), os.path.join(tmp, "dst")
    for q in (src, dst):
        with open(q, "w") as fh:
            fh.write("x")
    os.chmod(src, 0o640)
    os.utime(src, ns=(1500000000123456789, 1600000000987654321))
    shutil.copystat(src, dst)
    sd, ss = os.stat(dst), os.stat(src)
    print(oct(stat.S_IMODE(sd.st_mode)), sd.st_atime_ns == ss.st_atime_ns, sd.st_mtime_ns == ss.st_mtime_ns)
    tree = os.path.join(tmp, "tree")
    os.mkdir(tree)
    with open(os.path.join(tree, "a"), "w") as fh:
        fh.write("a")
    os.symlink("a", os.path.join(tree, "l"))
    shutil.copytree(tree, os.path.join(tmp, "tree2"), symlinks=True)
    print(sorted(os.listdir(os.path.join(tmp, "tree2"))), os.readlink(os.path.join(tmp, "tree2", "l")))
    with tempfile.TemporaryDirectory(dir=tmp) as td:
        with tempfile.NamedTemporaryFile(dir=td) as nt:
            print(oct(stat.S_IMODE(os.stat(nt.name).st_mode)))
        print(os.listdir(td))
    from pathlib import Path
    pp = Path(tmp) / "pp"
    pp.touch()
    pp.chmod(0o640)
    link = Path(tmp) / "pplink"
    link.symlink_to("pp")
    print(oct(stat.S_IMODE(pp.stat().st_mode)), link.readlink(), link.is_symlink(), link.resolve() == pp.resolve())
    link.unlink()
    pp.unlink()
finally:
    os.chdir(old)
    shutil.rmtree(tmp, ignore_errors=True)
print(os.path.exists(tmp))
'''


def test_path_function_values(jvm_kit, tmp_path):
    proc = _run(jvm_kit, T20_VALUES, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == (
        "../target.txt True\n"
        "../target.txt True ../target.txt\n"
        "1023 1023 True 1023\n"
        "1024 1024 True 1024\n"
        "1025 1025 True 1025\n"
        "3000 3000 True 3000\n"
        "4000 4000 True 4000\n"
        "True True\n"
        "1250000000 2500000000\n"
        "0o640 True True\n"
        "['a', 'l'] a\n"
        "0o600\n"
        "[]\n"
        "0o640 pp True True\n"
        "False\n"
    )
