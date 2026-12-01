# SPDX-License-Identifier: GPL-3.0-or-later
import os

# asyncio subprocesses with pipes on the Windows ProactorEventLoop, and on POSIX on the selector loop with /bin/sh
# children, exit watched through os.pidfd_open (the posix branch, N3 ticket 10). SAFETY (posix): every child is
# /bin/sh running only shell builtins (no grandchild survives a signal to the shell), every await on a child is inside
# asyncio.wait_for, a child whose wait fails is killed and reaped, the whole run is under asyncio.wait_for(60), and the
# only signals go to the script's own children.
print(os.name)

if os.name == "nt":
    import asyncio
    import subprocess

    comspec = os.environ["ComSpec"]

    async def main():
        p = await asyncio.create_subprocess_exec(comspec, "/c", "echo", "hi", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = await p.communicate()
        print(out, err, p.returncode, type(p.pid).__name__)

        # stdin through communicate
        p = await asyncio.create_subprocess_exec("sort", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        out, err = await p.communicate(b"pear\r\napple\r\nfig\r\n")
        print(out, err, p.returncode)

        # exit codes and stderr
        p = await asyncio.create_subprocess_exec(comspec, "/c", "echo e1>&2&exit 3", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = await p.communicate()
        print(out, err, p.returncode)
        p = await asyncio.create_subprocess_exec(comspec, "/c", "exit 0")
        print(await p.wait(), p.returncode)

        # reading the stdout stream by line
        p = await asyncio.create_subprocess_exec(comspec, "/c", "echo one&echo two", stdout=subprocess.PIPE)
        lines = []
        while True:
            line = await p.stdout.readline()
            if not line:
                break
            lines.append(line)
        await p.wait()
        print(lines, p.returncode)

        # two children at once
        async def run(text):
            q = await asyncio.create_subprocess_exec(comspec, "/c", "echo", text, stdout=subprocess.PIPE)
            o, _ = await q.communicate()
            return o

        print(await asyncio.gather(run("first"), run("second")))

        # create_subprocess_shell
        p = await asyncio.create_subprocess_shell("echo shell", stdout=subprocess.PIPE)
        out, _ = await p.communicate()
        print(out, p.returncode)

        # terminate a long-running child
        p = await asyncio.create_subprocess_exec(comspec, "/c", "ping -n 30 127.0.0.1 >nul", stdout=subprocess.PIPE)
        p.terminate()
        print(await p.wait() != 0)
        try:
            await asyncio.create_subprocess_exec("pyjvm-no-such-program-xyz")
        except FileNotFoundError as e:
            print("FileNotFoundError", e.winerror)

    asyncio.run(main())
elif os.name == "posix":
    import asyncio
    import asyncio.unix_events
    import signal
    import subprocess

    T = 20
    SH = "/bin/sh"

    async def finish(p, data=None):
        # communicate under a timeout; a child left running is killed and reaped
        try:
            return await asyncio.wait_for(p.communicate(data), T)
        finally:
            if p.returncode is None:
                p.kill()
                await asyncio.wait_for(p.wait(), T)

    async def main():
        loop = asyncio.get_running_loop()
        print(type(loop).__name__, asyncio.unix_events.can_use_pidfd())
        p = await asyncio.create_subprocess_exec(SH, "-c", "echo hi", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = await finish(p)
        print(out, err, p.returncode, type(p.pid).__name__)

        # stdin through communicate (2000 lines read by the shell)
        p = await asyncio.create_subprocess_exec(SH, "-c", 'n=0; while read l; do n=$((n+1)); last=$l; done; echo "$n $last"',
                                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        out, err = await finish(p, b"".join(b"line %d\n" % i for i in range(2000)))
        print(out, err, p.returncode)

        # exit codes and stderr
        p = await asyncio.create_subprocess_exec(SH, "-c", "echo e1 >&2; exit 3", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = await finish(p)
        print(out, err, p.returncode)
        p = await asyncio.create_subprocess_exec(SH, "-c", "exit 0")
        try:
            print(await asyncio.wait_for(p.wait(), T), p.returncode)
        finally:
            await finish(p)

        # reading the stdout stream by line
        p = await asyncio.create_subprocess_exec(SH, "-c", "echo one; echo two", stdout=subprocess.PIPE)
        lines = []
        try:
            while True:
                line = await asyncio.wait_for(p.stdout.readline(), T)
                if not line:
                    break
                lines.append(line)
            await asyncio.wait_for(p.wait(), T)
        finally:
            await finish(p)
        print(lines, p.returncode)

        # two children at once
        async def run(text):
            q = await asyncio.create_subprocess_exec(SH, "-c", 'echo "$1"', "sh", text, stdout=subprocess.PIPE)
            o, _ = await finish(q)
            return o

        print(await asyncio.gather(run("first"), run("second")))

        # create_subprocess_shell, and an explicit environment
        p = await asyncio.create_subprocess_shell("echo shell", stdout=subprocess.PIPE)
        out, _ = await finish(p)
        print(out, p.returncode)
        p = await asyncio.create_subprocess_exec(SH, "-c", 'echo "$PYJVM_T10"', stdout=subprocess.PIPE, env={"PYJVM_T10": "from env"})
        out, _ = await finish(p)
        print(out, p.returncode)

        # terminate a child blocked in a shell builtin (read on a pipe nobody writes)
        p = await asyncio.create_subprocess_exec(SH, "-c", "read x", stdin=subprocess.PIPE)
        try:
            p.terminate()
            print(await asyncio.wait_for(p.wait(), T) == -signal.SIGTERM)
        finally:
            await finish(p)
        missing = "/nonexistent-pyjvm-t10/no-such-program"
        try:
            await asyncio.create_subprocess_exec(missing)
        except FileNotFoundError as e:
            print("FileNotFoundError", e.errno, e.filename == missing)

    asyncio.run(asyncio.wait_for(main(), 60))
