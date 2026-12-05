# Spike helper (curses ticket 1): compile a script with the slot's compiler and exec the JVM on it (same pid, so a signal
# sent to this process by pty_run reaches the JVM). usage: jrun.py script.py [args]. Env: PYJVM_TREE, PYJVM_BUILD_CACHE.
import os
import sys
from pathlib import Path

tree = Path(os.environ["PYJVM_TREE"])
sys.path.insert(0, str(tree))
from pyjvm315.classfile import DEFAULT_TARGET  # noqa: E402
from pyjvm315.driver import compile_file  # noqa: E402
from pyjvm315.hostver import reference_stdlib, reference_version  # noqa: E402
from pyjvm315.selfhost import cached_build  # noqa: E402

script = Path(sys.argv[1]).resolve()
runtime_dir, stage1 = cached_build(Path(os.environ["PYJVM_BUILD_CACHE"]), selfhosted=True)
out = Path(os.environ.get("T1_CLS", "/tmp/t1cls")) / script.stem
out.mkdir(parents=True, exist_ok=True)
compile_file(script, out, "SpikeMain", target=DEFAULT_TARGET)
env = dict(os.environ)
if env.pop("T1_PCC0", None):
    # the harness interpreter itself must not coerce (PEP 538 would put LC_CTYPE=C.UTF-8 into the JVM's environment);
    # the JVM then sees the caller's variables as given, with PYTHONCOERCECLOCALE removed again
    env.pop("PYTHONCOERCECLOCALE", None)
env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
cp = os.pathsep.join([str(out), str(runtime_dir), str(stage1)])
argv = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
        "-cp", cp, "pyjvm315.runtime.Launcher", "SpikeMain", *sys.argv[2:]]
os.execvpe("java", argv, env)
