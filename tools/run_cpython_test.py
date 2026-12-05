# SPDX-License-Identifier: GPL-3.0-or-later
"""Run CPython Lib/test modules on pyJVM and compare per-test results with CPython (roadmap P3-05).

usage: python3.15 tools/run_cpython_test.py [--corpus DIR] [--python EXE] [--jvm-only | --cpython-only]
                                            [-v] [-k PATTERN]... test_bool test_tuple ...

The corpus is a CPython checkout's ``Lib`` directory (default /tmp/claude-0/cpython/Lib, or $PYJVM_CPYTHON_LIB). Only its
``test`` package is put on the path (via a symlink directory); the standard library comes from the reference interpreter.
PYJVM_CACHE / PYJVM_BUILD_CACHE select the persistent compile caches (default ~/.cache/pyjvm). Exit status is 0 when
every compared test has the same status on both lanes.

--pty (POSIX only): each lane's child gets stdin, stdout and stderr on a private pty, as tools/pty_run.py does (the master
is opened with O_NOCTTY; the child runs in its own session), with TERM=xterm and a 24x80 window. RESULT and SUMMARY lines
are parsed from the drained bytes. Run it only from a script under ``setsid -w`` (test_curses and its like open /dev/tty).
Without the option nothing changes.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pyjvm315.classfile import DEFAULT_TARGET  # noqa: E402
from pyjvm315.driver import compile_file  # noqa: E402
from pyjvm315.hostver import reference_stdlib, reference_version  # noqa: E402
from pyjvm315.selfhost import cached_build  # noqa: E402

RUNNER = ROOT / "tools" / "pyjvm_regrtest.py"


PTY = False   # set by --pty: each lane's child gets stdin, stdout and stderr on a private pty (tools/pty_run.py)
PTY_RUN = ROOT / "tools" / "pty_run.py"
_PTY_LINE = re.compile(r"(RESULT|SUMMARY) (\S+) (.*)")


def parse(output):
    results, summaries = {}, {}
    if PTY:
        # curses output can precede a line that has no newline of its own, and a pty adds carriage returns: the
        # keywords are searched for inside each line, not only at its start: the first RESULT or SUMMARY in a line
        # wins and its status is the rest of that line (the pattern's (.*) is greedy).
        for line in output.replace("\r", "").split("\n"):
            m = None
            for m in _PTY_LINE.finditer(line):
                pass
            if m is not None:
                (results if m.group(1) == "RESULT" else summaries)[m.group(2)] = m.group(3)
        return results, summaries
    for line in output.splitlines():
        if line.startswith("RESULT "):
            _, test_id, status = line.split(" ", 2)
            results[test_id] = status
        elif line.startswith("SUMMARY "):
            _, name, rest = line.split(" ", 2)
            summaries[name] = rest
    return results, summaries


def _run(argv, env, timeout):
    if not PTY:
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
    if os.name != "posix":
        raise SystemExit("--pty needs a POSIX system")
    spec = importlib.util.spec_from_file_location("pty_run", PTY_RUN)
    pty_run = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("pty_run", pty_run)
    spec.loader.exec_module(pty_run)
    res = pty_run.run(argv, timeout=timeout, env=dict(env, TERM="xterm"))
    if res.timed_out:
        raise subprocess.TimeoutExpired(argv, timeout)
    # the pty carries stdout and stderr as one stream
    return subprocess.CompletedProcess(argv, res.returncode, res.output.decode("utf-8", "replace"), "")


def run_cpython(python, env, args, timeout):
    return _run([python, str(RUNNER), *args], env, timeout)


def run_jvm(python, env, args, timeout):
    build_root = Path(os.environ.get("PYJVM_BUILD_CACHE") or Path.home() / ".cache" / "pyjvm-build")
    runtime_dir, stage1 = cached_build(build_root, selfhosted=True)
    with tempfile.TemporaryDirectory(prefix="pyjvm-regrtest-") as td:
        out = Path(td)
        compile_file(RUNNER, out, "RunTest", target=DEFAULT_TARGET)
        classpath = os.pathsep.join([str(out), str(runtime_dir), str(stage1)])
        jenv = dict(env, PYJVM_LANG_VERSION="%d.%d" % reference_version(python),
                    PYJVM_STDLIB=os.environ.get("PYJVM_STDLIB") or reference_stdlib(python))
        return _run(["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8", "-cp", classpath,
                     "pyjvm315.runtime.Launcher", "RunTest", *args], jenv, timeout)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tests", nargs="+", help="test module names, e.g. test_bool")
    ap.add_argument("--corpus", default=os.environ.get("PYJVM_CPYTHON_LIB", "/tmp/claude-0/cpython/Lib"))
    ap.add_argument("--python", default="python3.15", help="reference interpreter (also supplies the stdlib)")
    ap.add_argument("--jvm-only", action="store_true")
    ap.add_argument("--cpython-only", action="store_true")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("-k", dest="patterns", action="append", default=[], help="test id substring (fnmatch); repeatable")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--save", metavar="PREFIX", help="write each lane's raw stdout/stderr to PREFIX.<lane>.out/.err")
    ap.add_argument("--pty", action="store_true", help="POSIX only: run each lane's child on a private pty (see the module doc)")
    ns = ap.parse_args(argv)
    global PTY
    PTY = ns.pty
    args = (["-v"] if ns.v else []) + [a for p in ns.patterns for a in ("-k", p)] + ns.tests
    status = 0
    with tempfile.TemporaryDirectory(prefix="pyjvm-testpath-") as path:
        (Path(path) / "test").symlink_to(Path(ns.corpus) / "test")
        env = dict(os.environ, PYTHONPATH=path)
        cpy = jvm = None
        if not ns.jvm_only:
            cpy = run_cpython(ns.python, env, args, ns.timeout)
        if not ns.cpython_only:
            jvm = run_jvm(ns.python, env, args, ns.timeout)
    if ns.save:
        for lane, proc in (("cpython", cpy), ("jvm", jvm)):
            if proc:
                Path(ns.save + "." + lane + ".out").write_text(proc.stdout, encoding="utf-8")
                Path(ns.save + "." + lane + ".err").write_text(proc.stderr, encoding="utf-8")
    cres, csum = parse(cpy.stdout) if cpy else ({}, {})
    jres, jsum = parse(jvm.stdout) if jvm else ({}, {})
    if jvm and not jres:
        # --pty: stderr is "" (one stream); show the tail of the drained pty output instead
        print("JVM produced no results; %s tail:\n" % ("output" if PTY else "stderr")
              + "\n".join((jvm.stdout.replace("\r", "") if PTY else jvm.stderr).splitlines()[-15:]))
        status = 1
    for name in ns.tests:
        print("%-24s CPython: %s" % (name, csum.get(name, "-")))
        print("%-24s JVM:     %s" % ("", jsum.get(name, "-")))
    if cpy and jvm:
        diffs = sorted(t for t in set(cres) | set(jres) if cres.get(t) != jres.get(t))
        for t in diffs:
            print("DIFF %s: CPython=%s JVM=%s" % (t, cres.get(t), jres.get(t)))
        same = len(set(cres) & set(jres)) - len([t for t in diffs if t in cres and t in jres])
        print("%d tests match, %d differ" % (same, len(diffs)))
        status = status or (1 if diffs else 0)
    elif jvm:
        counts = {}
        for s in jres.values():
            counts[s] = counts.get(s, 0) + 1
        print(counts)
    return status


if __name__ == "__main__":
    sys.exit(main())
