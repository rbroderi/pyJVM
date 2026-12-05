# drv_f.py: like tools/pty_run.py (private pty from posix_openpt+O_NOCTTY, child in its own session with the slave as its
# controlling terminal, deadline on every loop, one signal to the child's own pid only), but it also reads the pty's termios
# state through the MASTER before the child starts and after it exited, which pty_run does not expose.
# usage: drv_f.py LOG TIMEOUT [SIGNAME@SECONDS|-] -- cmd...
import fcntl
import os
import select
import signal
import subprocess
import sys
import termios
import time

log, timeout, sigspec = sys.argv[1], float(sys.argv[2]), sys.argv[3]
cmd = sys.argv[5:] if sys.argv[4] == "--" else sys.argv[4:]
sig = None
if sigspec != "-":
    n, _, s = sigspec.partition("@")
    sig = (int(getattr(signal, "SIG" + n)), float(s))

master = os.posix_openpt(os.O_RDWR | os.O_NOCTTY)
os.grantpt(master)
os.unlockpt(master)
os.set_blocking(master, False)
slave = os.open(os.ptsname(master), os.O_RDWR | os.O_NOCTTY)
termios.tcsetwinsize(slave, (24, 80))
before = termios.tcgetattr(master)
chunks = []
proc = None
rc = None
timed_out = False
sent = False


def ctty():
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


start = time.monotonic()
deadline = start + timeout
try:
    env = dict(os.environ, TERM="xterm")
    proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, close_fds=True, start_new_session=True, preexec_fn=ctty, env=env)
    os.close(slave)
    slave = -1
    killed = False
    while True:
        now = time.monotonic()
        alive = proc.poll() is None
        if alive and now >= deadline and not killed:
            timed_out = killed = True
            proc.kill()
        elif alive and sig and not sent and now - start >= sig[1] and proc.pid > 1:
            os.kill(proc.pid, sig[0])
            sent = True
        if now >= deadline + 10:
            break
        r, _, _ = select.select([master], [], [], 0.05)
        if r:
            try:
                d = os.read(master, 65536)
            except (BlockingIOError, InterruptedError):
                d = None
            except OSError:
                d = b""
            if d:
                chunks.append(d)
            elif d is not None and not alive:
                break
        if not alive and not r:
            break
    rc = proc.wait(timeout=10)
    # drain what is left, then read the terminal state the dead child left behind
    t_end = time.monotonic() + 1
    while time.monotonic() < t_end:
        r, _, _ = select.select([master], [], [], 0.05)
        if not r:
            break
        try:
            d = os.read(master, 65536)
        except OSError:
            break
        if not d:
            break
        chunks.append(d)
    after = termios.tcgetattr(master)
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
    with open(log, "wb") as f:
        f.write(b"".join(chunks))

fl = {"ICANON": termios.ICANON, "ECHO": termios.ECHO, "ISIG": termios.ISIG, "IEXTEN": termios.IEXTEN}
same = [before[i] == after[i] for i in range(4)] + [before[6] == after[6]]
print("exit=%s%s signal_sent=%s elapsed=%.2fs" % (rc, " (timeout)" if timed_out else "", sent, time.monotonic() - start))
print("lflag before %#x after %#x; ICANON %s->%s ECHO %s->%s" % (before[3], after[3], bool(before[3] & termios.ICANON), bool(after[3] & termios.ICANON),
                                                              bool(before[3] & termios.ECHO), bool(after[3] & termios.ECHO)))
print("termios identical (iflag oflag cflag lflag cc): %s" % all(same))
