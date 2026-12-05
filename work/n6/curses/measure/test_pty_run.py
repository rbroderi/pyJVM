# SPDX-License-Identifier: GPL-3.0-or-later
"""test_pty_run.py TOOLS_DIR: checks of tools/pty_run.py (fix round 1). Run in WSL under `setsid -w timeout -k 5 120`,
stdin /dev/null. Every child lives at most 30 s; the log files go into this script's own mkdtemp, removed in a finally."""
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, sys.argv[1])
import pty_run  # noqa: E402

PY = sys.executable
D = tempfile.mkdtemp()
fails = []


def check(name, ok, info=""):
    print("%-34s %s %s" % (name, "ok" if ok else "FAIL", info))
    if not ok:
        fails.append(name)


try:
    r = pty_run.run([PY, "-c", "import tty,time; tty.setraw(0); time.sleep(3)"], timeout=5, feed=b"z" * 300000)
    check("1 large feed keeps the deadline", r.elapsed < 10 and r.returncode == 0, "elapsed %.1f rc %s" % (r.elapsed, r.returncode))
    r = pty_run.run([PY, "-c", "import tty,time; tty.setraw(0); time.sleep(30)"], timeout=3, feed=b"z" * 300000)
    check("1b large feed, child killed", r.elapsed < 8 and r.timed_out, "elapsed %.1f timed_out %s" % (r.elapsed, r.timed_out))
    r = pty_run.run(["sh", "-c", "(trap '' HUP; for i in $(seq 1500); do echo x; sleep 0.01; done) & exit 0"], timeout=3)
    check("2 grandchild cannot extend the run", r.elapsed < 7, "elapsed %.1f timed_out %s (with a controlling tty the exit hangs the tty up)" % (r.elapsed, r.timed_out))
    r = pty_run.run(["sh", "-c", "(trap '' HUP; exec 2>/dev/null; for i in $(seq 1500); do echo x; sleep 0.01; done) & sleep 20"], timeout=3)
    check("2c writer while the child lives", r.elapsed < 7 and r.timed_out, "elapsed %.1f timed_out %s" % (r.elapsed, r.timed_out))
    r = pty_run.run(["sh", "-c", "echo hi"], timeout=10)
    check("2b normal exit not timed_out", not r.timed_out and r.output.strip() == b"hi", repr(r.output))
    code = ("import os,signal,sys,tty,time\n"
            "tty.setcbreak(0)\n"
            "print('pg', os.tcgetpgrp(0) == os.getpgrp(), os.getsid(0) == os.getsid(os.getpid()), flush=True)\n"
            "os.close(os.open('/dev/tty', os.O_RDWR))\n"
            "print('devtty ok', flush=True)\n"
            "print('READY', flush=True)\n"
            "try:\n"
            "    time.sleep(20)\n"
            "except KeyboardInterrupt:\n"
            "    print('SIGINT', flush=True)\n")
    r = pty_run.run([PY, "-c", code], timeout=30, feed=b"\x03", feed_after=b"READY")
    o = r.output.decode()
    check("3 ^C gives SIGINT, tcgetpgrp(0)==pgid, /dev/tty", "SIGINT" in o and "pg True True" in o and "devtty ok" in o and r.elapsed < 10, repr(o))
    code = ("import sys,tty,time\n"
            "time.sleep(1)\n"
            "tty.setcbreak(0)\n"
            "print('READY', flush=True)\n"
            "print('got', sys.stdin.read(1), flush=True)\n")
    r = pty_run.run([PY, "-c", code], timeout=15, feed=b"q", feed_after=b"READY")
    check("4 --feed-after", b"got q" in r.output, repr(r.output))
    r = pty_run.run([PY, "-c", code], timeout=15, feed=b"q", feed_delay=2.0)
    check("4b feed_delay", b"got q" in r.output and r.elapsed >= 2.0, repr(r.output))
    r = pty_run.run([PY, "-c", code], timeout=3, feed=b"q", feed_after=b"NEVER")
    check("4c feed-after bounded by deadline", r.timed_out and b"got" not in r.output and r.elapsed < 8, "elapsed %.1f" % r.elapsed)
    lg = os.path.join(D, "a.log")
    r = pty_run.run(["sh", "-c", "echo before; sleep 20"], timeout=2, log=lg)
    check("5 log written on timeout", os.path.exists(lg) and b"before" in open(lg, "rb").read(), "")
    r = pty_run.run(["sh", "-c", "echo $TERM"], timeout=10)
    check("5b TERM defaults to xterm", r.output.strip() == b"xterm", repr(r.output))
    r = pty_run.run(["sh", "-c", "echo $TERM"], timeout=10, env={"PATH": os.environ["PATH"], "TERM": "vt100"})
    check("5c given env unchanged", r.output.strip() == b"vt100", repr(r.output))
    t0 = time.time()
    r = pty_run.run(["sh", "-c", "kill -TERM $$"], timeout=10)
    check("6 signal exit status", r.returncode == -15 and pty_run._status(r) == 143, str(r.returncode))
finally:
    shutil.rmtree(D, ignore_errors=True)
print("FAILED: %s" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
