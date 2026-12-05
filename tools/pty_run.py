# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a command with stdin, stdout and stderr on a private pseudo-terminal (N6 curses plan, 2.2 and 2.3).

    pty_run.py --timeout N --log FILE [--rows R] [--cols C] [--feed HEX [--feed-delay S] [--feed-after HEX]]
               [--signal NAME@SECONDS] -- cmd ...

The pty master is opened with posix_openpt(O_RDWR | O_NOCTTY) and the slave with O_NOCTTY, so the runner (this process)
never gains a controlling terminal. The child runs in its own session (start_new_session) and, in the child only, the
slave becomes the controlling terminal of that new session (ioctl TIOCSCTTY after setsid), so a ^C written to the master
raises SIGINT in the child's foreground group, SIGWINCH reaches it, and /dev/tty opens. This uses preexec_fn, which is
safe here because pty_run is single-threaded (no other thread can hold a lock across the fork); nothing of the runner's
own session, terminal or descriptors 0-2 is touched. The master is non-blocking and is drained into FILE (and the
result). Optional input bytes (--feed, hex) are written to the master when the child started, after --feed-delay seconds
and, with --feed-after HEX, only once those bytes appeared in the child's output (a child sets cbreak or raw before it
prints its marker); the write never blocks, and the overall deadline covers the wait, the writes and every drain. One
signal is sent to the child's pid (never to a process group, never to a pid <= 1) after the given delay. At the limit
the child is killed and reaped; the final drain also ends at the limit (a grandchild that keeps writing cannot extend
the run), and `timed_out` says the limit was reached. The child's environment is the caller's with TERM defaulted to
xterm when the caller passes no env (a given env is used unchanged). The exit status is the child's (128 + signal number
when it was killed by a signal, 124 when the limit was reached). The log is written in a `finally`.

Importable: run(argv, ...) returns a Result, for pytest. POSIX only; runs under the reference CPython (3.13 or newer,
for os.posix_openpt) and under pyJVM. The module removes no file; the only file it writes is the log it is given.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import select
import signal
import subprocess
import sys
import time
from dataclasses import dataclass


@dataclass
class Result:
    returncode: int        # child's exit status; negative for a signal (as subprocess); None-free
    output: bytes          # everything drained from the master
    timed_out: bool        # the time limit was reached (child killed, or the final drain cut off)
    signal_sent: bool      # the --signal was delivered
    elapsed: float


def _signal_number(name: str) -> int:
    name = name.upper()
    if not name.startswith("SIG"):
        name = "SIG" + name
    return int(getattr(signal, name))


def _parse_signal(spec):
    """'NAME@SECONDS' -> (signal number, seconds); None passes through."""
    if spec is None:
        return None
    if isinstance(spec, tuple):
        return (_signal_number(spec[0]) if isinstance(spec[0], str) else int(spec[0]), float(spec[1]))
    name, _, secs = spec.partition("@")
    return (_signal_number(name), float(secs or 0))


def run(argv, timeout=60.0, log=None, rows=24, cols=80, feed=b"", signal_spec=None, env=None, cwd=None,
        feed_delay=0.0, feed_after=b"") -> Result:
    """Run argv on a private pty and return a Result. `signal_spec` is 'NAME@SECONDS' or (name-or-number, seconds)."""
    if os.name != "posix":
        raise OSError("pty_run needs a POSIX system")
    import termios  # POSIX only

    sig = _parse_signal(signal_spec)
    if env is None:
        env = dict(os.environ, TERM="xterm")
    master = os.posix_openpt(os.O_RDWR | os.O_NOCTTY)
    slave = -1
    proc = None
    chunks = []
    timed_out = False
    sent = False
    rc = -9
    start = time.monotonic()
    deadline = start + timeout

    def make_controlling():      # runs in the child after setsid; descriptor 0 is the slave
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    try:
        os.grantpt(master)
        os.unlockpt(master)
        os.set_blocking(master, False)
        slave = os.open(os.ptsname(master), os.O_RDWR | os.O_NOCTTY)
        termios.tcsetwinsize(slave, (rows, cols))
        proc = subprocess.Popen(list(argv), stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                                start_new_session=True, preexec_fn=make_controlling, env=env, cwd=cwd)
        os.close(slave)      # the child holds the slave now; the master then sees end of file when the child is gone
        slave = -1
        pending_feed = bytes(feed)
        seen = b""           # tail of the output, for --feed-after
        marker_seen = not feed_after
        eof = False
        gone_at = None       # when the child was first seen exited
        killed = False
        while True:
            now = time.monotonic()
            alive = proc.poll() is None
            if alive:
                if now >= deadline and not killed:
                    timed_out = True
                    killed = True
                    proc.kill()
                elif sig is not None and not sent and now - start >= sig[1] and proc.pid > 1:
                    os.kill(proc.pid, sig[0])
                    sent = True
            elif gone_at is None:
                gone_at = now
            if now >= deadline and not alive:
                timed_out = True            # the drain is cut off at the limit
                break
            if now >= deadline + 10:        # a killed child that never exits: give up waiting (reaped below)
                timed_out = True
                break
            want_write = bool(pending_feed) and alive and now - start >= feed_delay and marker_seen
            r, w, _ = select.select([master], [master] if want_write else [], [], 0.05)
            if w:
                try:
                    n = os.write(master, pending_feed[:4096])
                    pending_feed = pending_feed[n:]
                except (BlockingIOError, InterruptedError):
                    pass
                except OSError:
                    pending_feed = b""
            if r:
                try:
                    data = os.read(master, 65536)
                except (BlockingIOError, InterruptedError):
                    data = None
                except OSError:      # EIO: every slave descriptor is closed
                    data = b""
                if data:
                    chunks.append(data)
                    if not marker_seen:
                        seen = (seen + data)[-(len(feed_after) + 65536):]
                        marker_seen = feed_after in seen
                elif data is not None:
                    eof = True
            if not alive and (eof or (not r and now - gone_at >= 0.1)):
                break
        rc = proc.wait(timeout=10)
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        if slave >= 0:
            os.close(slave)
        os.close(master)
        if log is not None:
            with open(log, "wb") as f:
                f.write(b"".join(chunks))
    return Result(rc, b"".join(chunks), timed_out, sent, time.monotonic() - start)


def _status(res: Result) -> int:
    if res.timed_out:
        return 124
    if res.returncode < 0:
        return 128 - res.returncode
    return res.returncode


def main(args=None) -> int:
    p = argparse.ArgumentParser(prog="pty_run.py", description=__doc__.splitlines()[0])
    p.add_argument("--timeout", type=float, required=True, help="seconds before the child is killed")
    p.add_argument("--log", required=True, help="file that receives the drained bytes")
    p.add_argument("--rows", type=int, default=24)
    p.add_argument("--cols", type=int, default=80)
    p.add_argument("--feed", default="", help="hex bytes written to the master after the child starts")
    p.add_argument("--feed-delay", type=float, default=0.0, help="seconds to wait before writing the feed")
    p.add_argument("--feed-after", default="", help="hex bytes of child output to wait for before writing the feed")
    p.add_argument("--signal", default=None, help="NAME@SECONDS: one signal to the child's pid")
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    ns = p.parse_args(args)
    cmd = ns.cmd[1:] if ns.cmd and ns.cmd[0] == "--" else ns.cmd
    if not cmd:
        p.error("no command given")
    res = run(cmd, timeout=ns.timeout, log=ns.log, rows=ns.rows, cols=ns.cols, feed=bytes.fromhex(ns.feed),
              signal_spec=ns.signal, feed_delay=ns.feed_delay, feed_after=bytes.fromhex(ns.feed_after))
    sys.stderr.write("pty_run: exit %d%s%s, %d bytes, %.2fs\n" % (
        res.returncode, " (timeout)" if res.timed_out else "", " (signal sent)" if res.signal_sent else "",
        len(res.output), res.elapsed))
    return _status(res)


if __name__ == "__main__":
    sys.exit(main())
